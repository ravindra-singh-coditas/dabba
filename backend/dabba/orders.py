"""Daily orders, and covering for a cook who drops out."""
from datetime import timedelta

from . import cooks
from .core import alert, at, clock, decrypt, km, notify, one, rows, scalar, setting

ACTIVE = ("planned", "confirmed")


def _lock(t, day):
    t.execute("SELECT pg_advisory_xact_lock(7001, %s)", (day.toordinal(),))


def _with_diet(t, sql, *args):
    ms = rows(t, f"""SELECT m.*, mb.diet_enc, a.lat, a.lon, h.payer_id FROM meals m JOIN members mb ON mb.id=m.member_id
        JOIN addresses a ON a.id=m.address_id JOIN households h ON h.id=m.household_id WHERE {sql} ORDER BY m.id FOR UPDATE OF m""", *args)
    for m in ms:
        m["diet"] = decrypt(m.pop("diet_enc"))
    return ms


def _update_many(t, sql, data):
    if data:
        with t.cursor() as c:
            c.executemany(sql, data)


def release(t, ms, to="freed"):
    """Give back a cook's seats. Freed seats are for backup only; None returns them for sale."""
    n = {}
    for m in ms:
        n[(m["cook_id"], m["date"])] = n.get((m["cook_id"], m["date"]), 0) + 1
    for (c, d), k in sorted(n.items()):
        t.execute("UPDATE cook_days SET reserved=reserved-%s, freed=freed+%s WHERE cook_id=%s AND date=%s",
                  (k, k if to == "freed" else 0, c, d))


def confirm_day(t, day):
    """Turn tomorrow's planned meals into confirmed orders. Safe to repeat: it only touches planned meals."""
    _lock(t, day)
    ms = _with_diet(t, "m.date=%s AND m.status='planned'", day)
    menu = cooks.dishes_for(t, {m["cook_id"] for m in ms}, [day])
    good, bad = [], []
    for m in ms:
        ok, dish = cooks.choose(menu.get((m["cook_id"], day)), m["diet"])
        (good if ok else bad).append((m, dish))
    _update_many(t, "UPDATE meals SET status='confirmed', dish_id=%s WHERE id=%s", [(d["id"] if d else None, m["id"]) for m, d in good])
    for cid in sorted({m["cook_id"] for m in ms if not menu.get((m["cook_id"], day))}):
        alert(t, "menu_missing", f"menu-day:{cid}:{day}", f"{cooks.get(t, cid, False)['kitchen']} has no menu for {day:%d %b}", day=day, cook_id=cid)
    if bad:
        release(t, [m for m, _ in bad])
        cover(t, day, [m for m, _ in bad], f"diet:{day}", "Unsafe or unknown dishes")
    return {"confirmed": len(good), "moved": len(bad)}


def cover(t, day, ms, cause, title):
    """Find another cook for each meal. Seats with the old cook must already be released.

    Diet, then room, then distance, then rating. A full matching is used, not first come first served,
    so one easy meal never takes the only seat a harder meal could use.
    """
    if not ms:
        return {"moved": 0, "unplaced": 0}
    _lock(t, day)
    now = clock.now()
    too_late = now > at(day, setting(t, "backup_until"))
    ids = [m["id"] for m in ms]
    past = {}
    for r in rows(t, "SELECT meal_id, from_cook FROM meal_moves WHERE meal_id=ANY(%s)", ids):
        past.setdefault(r["meal_id"], set()).add(r["from_cook"])
    placed = {} if too_late else match(t, day, ms, past)
    names = {c["id"]: c for c in rows(t, "SELECT id,kitchen,user_id FROM cooks")}
    for m in ms:
        c = placed.get(m["id"])
        if c:
            _assign(t, m, c["cook_id"], c["dish"], title)
            notify(t, m["payer_id"], f"moved:{m['id']}:{c['cook_id']}", f"{names[c['cook_id']]['kitchen']} is cooking your lunch on {day:%d %b}. It fits your diet.")
        else:
            status = "needs_backup" if too_late else "unfulfilled"
            t.execute("UPDATE meals SET status=%s WHERE id=%s", (status, m["id"]))
            t.execute("INSERT INTO meal_moves (meal_id,from_cook,to_cook,reason,at) VALUES (%s,%s,NULL,%s,%s)", (m["id"], m["cook_id"], title, now))
            if not too_late:
                notify(t, m["payer_id"], f"none:{m['id']}", f"We could not find a cook for your lunch on {day:%d %b}. You will not be charged.")
    for cid in sorted({c["cook_id"] for c in placed.values()}):
        notify(t, names[cid]["user_id"], f"standby:{cid}:{cause}:{now:%H%M%S}", f"Standby used: {sum(c['cook_id'] == cid for c in placed.values())} more meals on {day:%d %b}.")
    left = [m["id"] for m in ms if m["id"] not in placed]
    act = max(now, at(day, setting(t, "backup_until")))
    alert(t, "backup", cause, f"{title}: {len(placed)} of {len(ms)} meals moved" + (f", {len(left)} need you" if left else ""),
          day=day, act_by=act, meals=len(ms), unplaced=left)
    from . import delivery
    delivery.sync_routes(t, {m["route_id"] for m in ms if m["route_id"]})
    return {"moved": len(placed), "unplaced": len(left)}


def candidates(t, day, ms, past):
    """Cooks with agreed or freed room that day, and for each meal those who are safe and close enough."""
    cs = {c["id"]: c for c in rows(t, "SELECT * FROM cooks WHERE status='approved' ORDER BY id")}
    cooks.ensure_days(t, cs, [day])
    room = {r["cook_id"]: r["freed"] + r["standby"] for r in rows(t,
            "SELECT * FROM cook_days WHERE date=%s AND NOT out AND cook_id=ANY(%s) ORDER BY cook_id FOR UPDATE", day, list(cs))}
    menu = cooks.dishes_for(t, cs, [day])
    score, mean = cooks.scores(t)
    radius = setting(t, "radius_km")
    prefs = {}
    for m in ms:
        opts = []
        for cid, c in cs.items():
            if not room.get(cid) or cid == m["cook_id"] or cid in past.get(m["id"], ()):
                continue
            dish = next((d for d in menu.get((cid, day), []) if cooks.safe(d, m["diet"])), None)
            dist = km(c["lat"], c["lon"], m["lat"], m["lon"])
            if dish and dist <= radius:
                opts.append((round(dist, 1), -score.get(cid, (mean,))[0], cid, dish))
        prefs[m["id"]] = {cid: dish for _, _, cid, dish in sorted(opts, key=lambda o: o[:3])}
    return room, prefs


def match(t, day, ms, past):
    room, prefs = candidates(t, day, ms, past)
    seats = {c: [] for c in room}

    def place(mid, seen):
        for cid in prefs[mid]:
            if cid in seen:
                continue
            seen.add(cid)
            if len(seats[cid]) < room[cid]:
                seats[cid].append(mid)
                return True
            for other in list(seats[cid]):
                if place(other, seen):
                    seats[cid].remove(other)
                    seats[cid].append(mid)
                    return True
        return False

    for m in sorted(ms, key=lambda m: (len(prefs[m["id"]]), m["id"])):
        place(m["id"], set())
    return {mid: {"cook_id": c, "dish": prefs[mid][c]} for c, mids in seats.items() for mid in mids}


def _assign(t, m, cook_id, dish, reason):
    """Take one freed or standby seat. The database refuses if there is none."""
    got = one(t, """UPDATE cook_days SET reserved=reserved+1, freed=freed-(freed>0)::int, standby=standby-(freed=0)::int
        WHERE cook_id=%s AND date=%s AND NOT out AND freed+standby>0 RETURNING cook_id""", cook_id, m["date"])
    if not got:
        from .core import AppError
        raise AppError("CAPACITY_FULL", "That cook has no standby room. Only the cook can raise the limit.")
    p = cooks.price(t, cook_id)
    cust = 0 if m["kind"] == "trial" else min(m["sub_price_paise"], p)
    t.execute("""UPDATE meals SET cook_id=%s, dish_id=%s, cook_price_paise=%s, price_paise=%s, status='confirmed',
        ready_at=NULL, rider_arrived_at=NULL WHERE id=%s""", (cook_id, dish["id"], p, cust, m["id"]))
    t.execute("INSERT INTO meal_moves (meal_id,from_cook,to_cook,reason,at) VALUES (%s,%s,%s,%s,%s)", (m["id"], m["cook_id"], cook_id, reason, clock.now()))


def cannot_cook(t, cook_id, day):
    _lock(t, day)
    cooks.ensure_days(t, [cook_id], [day])
    c = cooks.get(t, cook_id, False)
    ms = _with_diet(t, "m.cook_id=%s AND m.date=%s AND m.status IN ('planned','confirmed')", cook_id, day)
    t.execute("UPDATE cook_days SET out=true, reserved=reserved-%s, standby=0, freed=0 WHERE cook_id=%s AND date=%s", (len(ms), cook_id, day))
    t.execute("UPDATE alerts SET status='resolved' WHERE dedupe=%s", (f"unconfirmed:{cook_id}:{day}",))
    return cover(t, day, ms, f"out:{cook_id}:{day}", f"{c['kitchen']} can't cook")


def set_day(t, cook_id, day, limit, standby=None):
    """The cook changes one day's limit. Meals over the new limit go to other cooks."""
    from .core import AppError
    _lock(t, day)
    cooks.ensure_days(t, [cook_id], [day])
    cd = one(t, "SELECT * FROM cook_days WHERE cook_id=%s AND date=%s FOR UPDATE", cook_id, day)
    if cd["out"]:
        raise AppError("ALREADY_OUT", "You said you can't cook that day.")
    if limit < 0:
        raise AppError("BAD_LIMIT", "A limit cannot be below zero.", 422)
    over = cd["reserved"] - limit
    if over > 0:
        ms = _with_diet(t, "m.cook_id=%s AND m.date=%s AND m.status IN ('planned','confirmed')", cook_id, day)
        ms = sorted(ms, key=lambda m: cooks.restricted(m["diet"]))[:over]
        if len(ms) < over:
            raise AppError("ALREADY_COOKED", "Some of those meals are already cooked, so the limit can't go that low.")
        t.execute('UPDATE cook_days SET "limit"=%s, reserved=%s, standby=0, freed=0 WHERE cook_id=%s AND date=%s', (limit, limit, cook_id, day))
        return cover(t, day, ms, f"lowered:{cook_id}:{day}:{limit}", f"{cooks.get(t, cook_id, False)['kitchen']} lowered the limit")
    standby = min(cd["standby"], limit - cd["reserved"]) if standby is None else standby
    if standby < 0 or cd["reserved"] + standby > limit:
        raise AppError("BAD_LIMIT", f"You have {cd['reserved']} meals booked, so standby can be at most {limit - cd['reserved']}.", 422)
    t.execute('UPDATE cook_days SET "limit"=%s, standby=%s, freed=least(freed,%s) WHERE cook_id=%s AND date=%s',
              (limit, standby, limit - cd["reserved"] - standby, cook_id, day))
    return {"moved": 0, "unplaced": 0}


def recheck(t, member_id=None, cook_id=None, first=None, last=None):
    """After a diet or menu change, make sure every future meal is still safe."""
    first = first or clock.today()
    ms = _with_diet(t, """m.date>=%s AND (%s::date IS NULL OR m.date<=%s) AND m.status IN ('planned','confirmed')
        AND (%s::bigint IS NULL OR m.member_id=%s) AND (%s::bigint IS NULL OR m.cook_id=%s)""",
                    first, last, last, member_id, member_id, cook_id, cook_id)
    menu = cooks.dishes_for(t, {m["cook_id"] for m in ms}, {m["date"] for m in ms})
    out, bad = {"moved": 0, "unplaced": 0}, {}
    for m in ms:
        dishes = menu.get((m["cook_id"], m["date"]))
        if not dishes and m["status"] == "planned":
            continue  # checked again when the menu appears and when orders are created
        ok, dish = cooks.choose(dishes, m["diet"])
        if not ok:
            bad.setdefault(m["date"], []).append(m)
        elif m["status"] == "confirmed" and (dish or {}).get("id") != m["dish_id"]:
            t.execute("UPDATE meals SET dish_id=%s WHERE id=%s", (dish["id"] if dish else None, m["id"]))
    for day, group in sorted(bad.items()):
        release(t, group)
        r = cover(t, day, group, f"recheck:{member_id or ''}:{cook_id or ''}:{day}:{group[0]['id']}", "Dish no longer safe")
        out = {k: out[k] + r[k] for k in out}
    return out


def coverage(t, day):
    """Every active subscriber has a meal, a skip or an alert. Nobody is simply missing."""
    from .subs import is_working_day
    if not is_working_day(t, day):
        return {"uncovered": 0}
    confirm_day(t, day)
    gone = rows(t, """SELECT s.id, u AS member_id FROM subscriptions s, unnest(s.member_ids) u
        WHERE s.status='active' AND %s BETWEEN s.start_date AND s.end_date
        AND NOT EXISTS (SELECT 1 FROM meals m WHERE m.member_id=u AND m.date=%s AND m.status<>'cancelled')""", day, day)
    stuck = scalar(t, "SELECT count(*) FROM meals WHERE date=%s AND status IN ('planned','needs_backup')", day)
    if gone or stuck:
        alert(t, "coverage", f"coverage:{day}", f"{len(gone) + stuck} people have no lunch arranged for {day:%d %b}", day=day,
              act_by=at(day, setting(t, "backup_until")), meals=len(gone) + stuck, members=[g["member_id"] for g in gone])
    return {"uncovered": len(gone) + stuck}


def reassign(t, meal_id, cook_id, reason):
    """Operations moves one meal. Diet and limit rules still apply."""
    from .core import AppError, not_found
    from . import delivery
    day = scalar(t, "SELECT date FROM meals WHERE id=%s", meal_id)
    if not day:
        raise not_found("meal")
    _lock(t, day)
    m = _with_diet(t, "m.id=%s", meal_id)[0]
    if m["status"] not in ("planned", "confirmed", "needs_backup", "unfulfilled"):
        raise AppError("TOO_LATE", "That meal is already cooked, skipped or finished.")
    c = cooks.get(t, cook_id)
    cooks.ensure_days(t, [cook_id], [day])
    if cook_id == m["cook_id"] and m["status"] in ACTIVE:
        raise AppError("SAME_COOK", "That cook already has this meal.")
    dish = next((d for d in cooks.dishes_for(t, [cook_id], [day]).get((cook_id, day), []) if cooks.safe(d, m["diet"])), None)
    if not dish:
        raise AppError("DIET_CONFLICT", f"{c['kitchen']} has no dish that is safe for this person. This cannot be overridden.", 422)
    if not cooks.near(c, m, setting(t, "radius_km")):
        raise AppError("OUTSIDE_AREA", "That cook is too far from the address.", 422)
    if m["status"] in ACTIVE:
        release(t, [m])
    _assign(t, m, cook_id, dish, reason)
    notify(t, m["payer_id"], f"moved:{m['id']}:{cook_id}:{clock.now():%H%M%S}", f"{c['kitchen']} is cooking your lunch on {day:%d %b}.")
    if m["route_id"]:
        delivery.sync_routes(t, {m["route_id"]})
