"""Routes, offline-safe delivery events and steel boxes."""
import uuid
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from . import fairness, ledger
from .core import AppError, alert, at, clock, decrypt, km, not_found, notify, one, rows, scalar, setting

OPEN = ("confirmed", "ready", "picked_up")


def create_route(t, rider_id, day, meal_ids=None, cook_ids=None):
    if scalar(t, "SELECT role FROM users WHERE id=%s", rider_id) != "rider":
        raise not_found("rider")
    ms = rows(t, """SELECT id FROM meals WHERE date=%s AND route_id IS NULL AND status IN ('confirmed','ready')
        AND (id=ANY(%s) OR cook_id=ANY(%s)) ORDER BY id FOR UPDATE""", day, meal_ids or [], cook_ids or [])
    if not ms:
        raise AppError("NO_MEALS", "None of those meals are confirmed and waiting for a rider.")
    rid = scalar(t, "INSERT INTO routes (rider_id,date) VALUES (%s,%s) RETURNING id", rider_id, day)
    t.execute("UPDATE meals SET route_id=%s WHERE id=ANY(%s)", (rid, [m["id"] for m in ms]))
    sync_routes(t, {rid})
    return {"route_id": rid, "meals": len(ms)}


def sync_routes(t, ids):
    """Make each route's stops match its meals. Finished stops never change, and pickups come before drops."""
    for rid in sorted(ids):
        r = one(t, "SELECT * FROM routes WHERE id=%s FOR UPDATE", rid)
        t.execute("UPDATE meals SET route_id=NULL WHERE route_id=%s AND status IN ('skipped','unfulfilled','cancelled','needs_backup')", (rid,))
        ms = rows(t, """SELECT m.*, a.lat alat, a.lon alon, c.lat clat, c.lon clon FROM meals m JOIN addresses a ON a.id=m.address_id
            JOIN cooks c ON c.id=m.cook_id WHERE m.route_id=%s ORDER BY m.id""", rid)
        live = [m for m in ms if m["status"] in OPEN]
        stops = rows(t, "SELECT * FROM stops WHERE route_id=%s ORDER BY seq", rid)
        have = {(s["kind"], s["cook_id"] or s["address_id"]): s for s in stops}
        picks = {m["cook_id"]: (m["clat"], m["clon"]) for m in live if m["status"] != "picked_up"}
        drops = {m["address_id"]: (m["alat"], m["alon"]) for m in live}
        for (kind, ref), s in have.items():
            if not s["done_at"] and ref not in (picks if kind == "pickup" else drops):
                t.execute("DELETE FROM stops WHERE id=%s", (s["id"],))
        mins = lambda a, b: km(*a, *b) / setting(t, "rider_kmph") * 60 + setting(t, "stop_minutes")
        order, here, todo = [], None, dict(picks)
        while todo:
            ref = min(todo, key=lambda k: (km(*here, *todo[k]) if here else 0, k))
            order.append(("pickup", ref, mins(here, todo[ref]) if here else 0))
            here = todo.pop(ref)
        pick_total = sum(x[2] for x in order)
        when = at(r["date"], setting(t, "pickup_by")) - timedelta(minutes=pick_total)
        todo = dict(drops)
        while todo:
            ref = min(todo, key=lambda k: (km(*here, *todo[k]) if here else 0, k))
            order.append(("drop", ref, mins(here, todo[ref]) if here else setting(t, "stop_minutes")))
            here = todo.pop(ref)
        seq = max([s["seq"] for s in stops if s["done_at"]], default=0)
        for kind, ref, gap in order:
            seq, when, s = seq + 1, when + timedelta(minutes=gap), have.get((kind, ref))
            if s and not s["done_at"]:
                t.execute("UPDATE stops SET seq=%s, planned_at=%s WHERE id=%s", (seq, when, s["id"]))
            else:
                t.execute(f"INSERT INTO stops (route_id,seq,kind,{'cook_id' if kind == 'pickup' else 'address_id'},planned_at) VALUES (%s,%s,%s,%s,%s)", (rid, seq, kind, ref, when))
            if kind == "pickup":
                t.execute("UPDATE meals SET slot_at=%s WHERE route_id=%s AND cook_id=%s AND handed_over_at IS NULL", (when, rid, ref))
            else:
                t.execute("""UPDATE meals SET planned_travel_min=greatest(0, extract(epoch FROM %s-slot_at)/60)::int
                    WHERE route_id=%s AND address_id=%s AND handed_over_at IS NULL""", (when, rid, ref))


def route_for(t, rider_id, day):
    """Everything the rider needs for the day, to be stored on the phone."""
    out = []
    for r in rows(t, "SELECT * FROM routes WHERE rider_id=%s AND date=%s ORDER BY id", rider_id, day):
        ms = rows(t, "SELECT id,cook_id,address_id,status FROM meals WHERE route_id=%s", r["id"])
        stops = []
        for s in rows(t, """SELECT s.*, c.kitchen, a.label, a.text_enc, u.name FROM stops s LEFT JOIN cooks c ON c.id=s.cook_id
                LEFT JOIN addresses a ON a.id=s.address_id LEFT JOIN households h ON h.id=a.household_id
                LEFT JOIN users u ON u.id=h.payer_id WHERE s.route_id=%s ORDER BY s.seq""", r["id"]):
            pick = s["kind"] == "pickup"
            hid = None if pick else scalar(t, "SELECT household_id FROM addresses WHERE id=%s", s["address_id"])
            stops.append({"stop_id": s["id"], "kind": s["kind"], "planned_at": s["planned_at"], "done": bool(s["done_at"]),
                          "title": s["kitchen"] if pick else s["name"].split()[0],
                          "address": None if pick else decrypt(s["text_enc"]),
                          "boxes": sum((m["cook_id"] == s["cook_id"] if pick else m["address_id"] == s["address_id"]) and m["status"] not in ("skipped", "cancelled", "unfulfilled") for m in ms),
                          "to_collect": [] if pick else [b["code"] for b in outstanding(t, hid)]})
        out.append({"route_id": r["id"], "stops": stops})
    t.execute("UPDATE routes SET last_seen_at=%s WHERE rider_id=%s AND date=%s", (clock.now(), rider_id, day))
    return {"date": day, "server_time": clock.now(), "routes": out}


# ---- events from the rider's phone
def process(t, rider_id, ev):
    """One saved action. A repeated ID returns the first answer and changes nothing."""
    try:
        eid = uuid.UUID(str(ev["event_id"]))
        dev = datetime.fromisoformat(ev["device_time"])
        offset = int(ev.get("clock_offset_ms") or 0)
        if dev.tzinfo is None:
            raise ValueError
    except (KeyError, ValueError, TypeError):
        return {"event_id": str(ev.get("event_id")), "status": "rejected", "message": "That record is damaged."}
    t.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 7))", (str(eid),))
    old = one(t, "SELECT rider_id,result FROM delivery_events WHERE event_id=%s", eid)
    if old:
        return old["result"] if old["rider_id"] == rider_id else {"event_id": str(eid), "status": "rejected", "message": "That record belongs to someone else."}
    now = clock.now()
    when = dev + timedelta(milliseconds=offset)
    adjusted = abs(offset) > 60_000
    if when > now:
        when, adjusted = now, adjusted or when - now > timedelta(minutes=1)
    try:
        with t.transaction():
            HANDLERS[ev["type"]](t, rider_id, ev, when, adjusted)
        res = {"event_id": str(eid), "status": "received"}
    except KeyError:
        res = {"event_id": str(eid), "status": "rejected", "message": "Unknown or incomplete action."}
    except AppError as e:
        res = {"event_id": str(eid), "status": "rejected", "message": e.message}
    t.execute("INSERT INTO delivery_events VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
              (eid, rider_id, str(ev.get("type")), dev, when, adjusted, now, Jsonb(res)))
    return res


def _stop(t, rider_id, stop_id, kind):
    s = one(t, "SELECT s.*, r.rider_id FROM stops s JOIN routes r ON r.id=s.route_id WHERE s.id=%s FOR UPDATE OF s", stop_id)
    if not s or s["kind"] != kind:
        raise not_found("stop")
    if s["rider_id"] != rider_id:
        raise AppError("NOT_YOURS", "That stop is on another rider's route.", 403)
    t.execute("UPDATE routes SET last_seen_at=%s WHERE id=%s", (clock.now(), s["route_id"]))
    return s


def _arrived(t, rider, ev, when, adj):
    s = _stop(t, rider, ev["stop_id"], "pickup")
    t.execute("UPDATE stops SET arrived_at=coalesce(arrived_at,%s) WHERE id=%s", (when, s["id"]))
    t.execute("UPDATE meals SET rider_arrived_at=coalesce(rider_arrived_at,%s) WHERE route_id=%s AND cook_id=%s", (when, s["route_id"], s["cook_id"]))


def _picked_up(t, rider, ev, when, adj):
    s = _stop(t, rider, ev["stop_id"], "pickup")
    t.execute("UPDATE stops SET done_at=coalesce(done_at,%s), arrived_at=coalesce(arrived_at,%s) WHERE id=%s", (when, when, s["id"]))
    t.execute("""UPDATE meals SET status=CASE WHEN status IN ('confirmed','ready') THEN 'picked_up' ELSE status END,
        handed_over_at=coalesce(handed_over_at,%s), rider_arrived_at=coalesce(rider_arrived_at,%s)
        WHERE route_id=%s AND cook_id=%s AND status IN ('confirmed','ready','picked_up','delivered','missing')""", (when, when, s["route_id"], s["cook_id"]))
    for code in ev.get("box_codes") or []:
        move_box(t, code, "rider", rider, when, create=True)
    t.execute("UPDATE alerts SET status='resolved' WHERE dedupe=%s", (f"late_pickup:{s['id']}",))


def _dropped(t, rider, ev, when, adj):
    s = _stop(t, rider, ev["stop_id"], "drop")
    place, who = ev.get("place", "customer"), (ev.get("recipient") or "").strip()
    if place not in ("customer", "reception"):
        raise AppError("BAD_PLACE", "Choose customer or reception.", 422)
    if place == "reception" and not who:
        raise AppError("RECIPIENT_NEEDED", "Enter the name of the person at reception.", 422)
    left = f"Reception, with {who}" if place == "reception" else "Handed over"
    ms = rows(t, """SELECT * FROM meals WHERE route_id=%s AND address_id=%s AND status IN ('confirmed','ready','picked_up','missing')
        ORDER BY id FOR UPDATE""", s["route_id"], s["address_id"])
    absent = set(ev.get("missing_meal_ids") or [])
    for m in ms:
        if m["id"] not in absent:
            deliver(t, m, when, adj, left)
    t.execute("UPDATE stops SET done_at=coalesce(done_at,%s) WHERE id=%s", (when, s["id"]))
    if absent & {m["id"] for m in ms}:
        alert(t, "short_drop", f"short:{s['id']}", f"{len(absent)} meals were not in the rider's bag", day=clock.today(), act_by=clock.now(), meals=len(absent), meal_ids=sorted(absent))
    hid = scalar(t, "SELECT household_id FROM addresses WHERE id=%s", s["address_id"])
    for code in ev.get("box_codes") or []:
        move_box(t, code, "customer", hid, when, create=True)
    if ev.get("box_codes"):
        box_pile(t, hid)


def deliver(t, m, when, adjusted, left):
    from . import growth
    if m["status"] == "missing":  # the drop was saved offline and arrived after someone gave up on it
        fairness.undo(t, m["id"])
    m = one(t, """UPDATE meals SET status='delivered', delivered_at=%s, time_adjusted=%s, left_at=%s WHERE id=%s AND status<>'delivered' RETURNING *""", when, adjusted, left, m["id"])
    if not m:
        return
    ledger.charge_meal(t, m)
    fairness.assess_late(t, m)
    growth.referral_check(t, m["household_id"])
    notify(t, scalar(t, "SELECT payer_id FROM households WHERE id=%s", m["household_id"]), f"delivered:{m['date']}:{m['household_id']}:{left}", f"Lunch is here. {left}.")


def _box_returned(t, rider, ev, when, adj):
    move_box(t, ev["box_code"], "rider", rider, when)


def _box_dropped_off(t, rider, ev, when, adj):
    move_box(t, ev["box_code"], "depot", None, when)


HANDLERS = {"arrived": _arrived, "picked_up": _picked_up, "dropped": _dropped,
            "box_returned": _box_returned, "box_dropped_off": _box_dropped_off}


# ---- boxes: each has exactly one holder
def move_box(t, code, to_type, to_id, when, create=False):
    code = str(code).strip().upper()
    if not code:
        raise AppError("BAD_BOX", "Scan or type the box number.", 422)
    b = one(t, "SELECT * FROM boxes WHERE code=%s FOR UPDATE", code)
    if not b and not create:
        raise AppError("UNKNOWN_BOX", f"Box {code} is not one of ours.", 404)
    if b and b["since"] > when:  # an older offline record must not undo a newer scan
        t.execute("INSERT INTO box_moves (code,to_type,to_id,at) VALUES (%s,%s,%s,%s)", (code, to_type, to_id, when))
        return
    t.execute("""INSERT INTO boxes VALUES (%s,%s,%s,%s) ON CONFLICT (code) DO UPDATE
        SET holder_type=excluded.holder_type, holder_id=excluded.holder_id, since=excluded.since""", (code, to_type, to_id, when))
    t.execute("INSERT INTO box_moves (code,to_type,to_id,at) VALUES (%s,%s,%s,%s)", (code, to_type, to_id, when))


def outstanding(t, hid):
    return rows(t, "SELECT code,since FROM boxes WHERE holder_type='customer' AND holder_id=%s ORDER BY since,code", hid)


def box_pile(t, hid):
    n = len(outstanding(t, hid))
    payer = scalar(t, "SELECT payer_id FROM households WHERE id=%s", hid)
    if n >= setting(t, "box_reminder_at"):
        notify(t, payer, f"boxes:{hid}:{clock.today()}", f"You have {n} Dabba boxes. Please hand them to the rider next time.")
    if n >= setting(t, "box_alert_at"):
        alert(t, "boxes", f"boxes:{hid}", f"{n} boxes not returned by one household", household_id=hid, boxes=n)


# ---- watching for trouble
def watch(t, day):
    now, limit = clock.now(), at(day, setting(t, "deliver_by"))
    found = 0
    for s in rows(t, """SELECT s.*, c.kitchen FROM stops s JOIN routes r ON r.id=s.route_id JOIN cooks c ON c.id=s.cook_id
            WHERE r.date=%s AND s.kind='pickup' AND s.done_at IS NULL AND s.planned_at<%s""", day, now):
        if now < at(day, setting(t, "pickup_by")):
            continue
        n = scalar(t, "SELECT count(*) FROM meals WHERE route_id=%s AND cook_id=%s AND status IN ('confirmed','ready')", s["route_id"], s["cook_id"])
        who = [r["name"] for r in rows(t, """SELECT DISTINCT u.name FROM meals m JOIN households h ON h.id=m.household_id JOIN users u ON u.id=h.payer_id
            WHERE m.route_id=%s AND m.cook_id=%s AND m.status IN ('confirmed','ready') ORDER BY 1""", s["route_id"], s["cook_id"])]
        late = int((now - s["planned_at"]).total_seconds() // 60)
        alert(t, "late_pickup", f"late_pickup:{s['id']}", f"{s['kitchen']}: pickup is {late} minutes late", day=day, act_by=limit, meals=n, customers=who, delay_minutes=late)
        found += 1
    for r in rows(t, "SELECT * FROM routes WHERE date=%s", day):
        stops = rows(t, "SELECT * FROM stops WHERE route_id=%s ORDER BY seq", r["id"])
        todo = [s for s in stops if not s["done_at"]]
        if not todo or now >= limit:
            continue
        done = [s for s in stops if s["done_at"]]
        slip = max(now - todo[0]["planned_at"], done[-1]["done_at"] - done[-1]["planned_at"] if done else timedelta(0), timedelta(0))
        eta = todo[-1]["planned_at"] + slip
        if eta > limit:
            n = scalar(t, "SELECT count(*) FROM meals WHERE route_id=%s AND status IN ('confirmed','ready','picked_up')", r["id"])
            alert(t, "route_risk", f"route_risk:{r['id']}", f"Route {r['id']} may finish at {eta.astimezone(now.tzinfo):%H:%M}", day=day, act_by=limit, meals=n, route_id=r["id"])
            found += 1
    return {"alerts": found}
