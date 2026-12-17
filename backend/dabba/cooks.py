"""Cooks, menus, prices, and the daily limit that is never exceeded."""
from datetime import timedelta

from .core import AppError, alert, at, clock, km, not_found, notify, one, rows, scalar, setting
from .accounts import ALLERGENS


def register(t, user_id, kitchen, lat, lon, licence_no=None, licence_expiry=None):
    return scalar(t, """INSERT INTO cooks (user_id,kitchen,lat,lon,licence_no,licence_expiry) VALUES (%s,%s,%s,%s,%s,%s)
        ON CONFLICT (user_id) DO UPDATE SET licence_no=excluded.licence_no, licence_expiry=excluded.licence_expiry
        RETURNING id""", user_id, kitchen, lat, lon, licence_no, licence_expiry)


def get(t, cook_id, approved=True):
    c = one(t, "SELECT * FROM cooks WHERE id=%s", cook_id)
    if not c or (approved and c["status"] != "approved"):
        raise not_found("cook")
    return c


def set_price(t, cook_id, paise):
    if not isinstance(paise, int) or paise <= 0:
        raise AppError("BAD_AMOUNT", "Enter a price above zero.", 422)
    t.execute("INSERT INTO cook_prices (cook_id,price_paise,effective_at) VALUES (%s,%s,%s)", (cook_id, paise, clock.now()))


def price(t, cook_id):
    p = scalar(t, "SELECT price_paise FROM cook_prices WHERE cook_id=%s ORDER BY effective_at DESC, id DESC LIMIT 1", cook_id)
    if not p:
        raise AppError("NO_PRICE", "This cook has not set a price yet.")
    return p


def set_defaults(t, cook_id, limit, standby):
    if not 0 <= standby <= limit:
        raise AppError("BAD_LIMIT", "Standby meals must fit inside your daily limit.", 422)
    t.execute("UPDATE cooks SET default_limit=%s, default_standby=%s WHERE id=%s", (limit, standby, cook_id))


def ensure_days(t, cook_ids, days):
    t.execute("""INSERT INTO cook_days (cook_id,date,"limit",standby)
        SELECT c.id, d, c.default_limit, c.default_standby FROM cooks c, unnest(%s::date[]) d WHERE c.id=ANY(%s)
        ORDER BY c.id, d ON CONFLICT DO NOTHING""", (list(days), list(cook_ids)))


def publish_menu(t, cook_id, week_start, dishes):
    """dishes: [{date, name, allergens, jain}]. Replaces the week's menu."""
    from . import orders
    if week_start.weekday():
        raise AppError("BAD_WEEK", "A menu week starts on a Monday.", 422)
    if not dishes:
        raise AppError("EMPTY_MENU", "Add at least one dish.", 422)
    week = [week_start + timedelta(days=i) for i in range(7)]
    for d in dishes:
        if d["date"] not in week:
            raise AppError("BAD_WEEK", f"{d['name']} is outside that week.", 422)
        if not isinstance(d.get("allergens"), list) or not isinstance(d.get("jain"), bool):
            raise AppError("DISH_UNTAGGED", f"{d['name']}: list its allergens or choose \"no allergens\", and say if it is Jain.", 422)
        if set(d["allergens"]) - set(ALLERGENS):
            raise AppError("UNKNOWN_ALLERGEN", f"{d['name']} has an unknown allergen.", 422)
    first = max(week[0], clock.today())
    t.execute("UPDATE dishes SET active=false WHERE cook_id=%s AND date BETWEEN %s AND %s", (cook_id, first, week[-1]))
    for d in dishes:
        if d["date"] >= first:
            t.execute("""INSERT INTO dishes (cook_id,date,name,allergens,jain) VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (cook_id,date,name) DO UPDATE SET allergens=excluded.allergens, jain=excluded.jain, active=true""",
                      (cook_id, d["date"], d["name"].strip(), d["allergens"], d["jain"]))
    return orders.recheck(t, cook_id=cook_id, first=first, last=week[-1])


def dishes_for(t, cook_ids, days):
    out = {}
    for d in rows(t, "SELECT * FROM dishes WHERE active AND cook_id=ANY(%s) AND date=ANY(%s) ORDER BY id", list(cook_ids), list(days)):
        out.setdefault((d["cook_id"], d["date"]), []).append(d)
    return out


def restricted(diet):
    return bool(diet["allergies"] or diet["jain"])


def safe(dish, diet):
    return not (set(dish["allergens"]) & set(diet["allergies"])) and (dish["jain"] or not diet["jain"])


def choose(dishes, diet):
    """(ok, dish). With no menu we cannot vouch for a restricted diet, so it is not ok."""
    for d in dishes or []:
        if safe(d, diet):
            return True, d
    return (not dishes and not restricted(diet)), None


def scores(t):
    """{cook: (score, count, plain average)} and the score of an unrated cook.

    A score starts half a star below the platform average and moves to the cook's own average as ratings
    arrive, so one perfect rating cannot beat a long good record.
    """
    rs = rows(t, "SELECT cook_id, count(food) n, sum(food) s FROM ratings WHERE food IS NOT NULL GROUP BY cook_id")
    n, s = sum(r["n"] for r in rs), sum(r["s"] for r in rs)
    mean = (s / n if n else 4.5) - 0.5
    w = setting(t, "new_cook_ratings")
    return {r["cook_id"]: ((r["s"] + w * mean) / (r["n"] + w), r["n"], r["s"] / r["n"]) for r in rs}, mean


def count_for(t, cook_id, day):
    """The cook's number for the day. No customer phone numbers or addresses."""
    from .core import decrypt
    ensure_days(t, [cook_id], [day])
    cd = one(t, "SELECT * FROM cook_days WHERE cook_id=%s AND date=%s", cook_id, day)
    ms = rows(t, """SELECT m.id, mb.name, mb.diet_enc, d.name AS dish FROM meals m JOIN members mb ON mb.id=m.member_id
        LEFT JOIN dishes d ON d.id=m.dish_id WHERE m.cook_id=%s AND m.date=%s
        AND m.status IN ('planned','confirmed','ready','picked_up','delivered') ORDER BY m.id""", cook_id, day)
    meals, by_dish = [], {}
    for m in ms:
        diet = decrypt(m["diet_enc"])
        by_dish[m["dish"] or "Menu not set"] = by_dish.get(m["dish"] or "Menu not set", 0) + 1
        if restricted(diet):
            meals.append({"meal_id": m["id"], "name": m["name"].split()[0], "dish": m["dish"], **diet})
    final = clock.now() >= at(day - timedelta(days=1), "20:05")
    return {"date": day, "meals": len(ms), "jain": sum(m["jain"] for m in meals), "special": meals, "by_dish": by_dish,
            "final": final, "limit": cd["limit"], "standby": cd["standby"], "out": cd["out"],
            "confirmed": bool(cd["confirmed_at"]), "ready": bool(cd["ready_at"])}


def confirm_cooking(t, cook_id, day):
    ensure_days(t, [cook_id], [day])
    if not one(t, "UPDATE cook_days SET confirmed_at=%s WHERE cook_id=%s AND date=%s AND NOT out RETURNING cook_id", clock.now(), cook_id, day):
        raise AppError("ALREADY_OUT", "You already said you can't cook that day.")
    t.execute("UPDATE alerts SET status='resolved' WHERE dedupe=%s", (f"unconfirmed:{cook_id}:{day}",))


def mark_ready(t, cook_id, day):
    now = clock.now()
    t.execute("UPDATE cook_days SET ready_at=coalesce(ready_at,%s) WHERE cook_id=%s AND date=%s", (now, cook_id, day))
    t.execute("UPDATE meals SET status='ready' WHERE cook_id=%s AND date=%s AND status='confirmed'", (cook_id, day))
    return t.execute("UPDATE meals SET ready_at=%s WHERE cook_id=%s AND date=%s AND status='ready' AND ready_at IS NULL", (now, cook_id, day)).rowcount


def remind_menus(t, friday):
    nxt = friday + timedelta(days=3)
    for c in rows(t, """SELECT c.* FROM cooks c WHERE status='approved' AND NOT EXISTS
            (SELECT 1 FROM dishes d WHERE d.cook_id=c.id AND d.active AND d.date BETWEEN %s AND %s)""", nxt, nxt + timedelta(days=6)):
        notify(t, c["user_id"], f"menu:{c['id']}:{nxt}", "Please publish next week's menu.")
        alert(t, "menu_missing", f"menu:{c['id']}:{nxt}", f"{c['kitchen']} has no menu for next week", day=friday, cook_id=c["id"])


def near(c, a, radius):
    return km(c["lat"], c["lon"], a["lat"], a["lon"]) <= radius
