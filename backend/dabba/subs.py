"""Monthly subscriptions: pay in advance, then skip, pause or redirect."""
from datetime import date, timedelta
import calendar

from . import accounts, cooks, ledger, money, orders
from .core import AppError, at, clock, not_found, one, rows, rupees, scalar, setting


def is_working_day(t, d):
    return d.weekday() < 5 and not one(t, "SELECT 1 AS x FROM holidays WHERE date=%s", d)


def working_days(t, first, last):
    off = {r["date"] for r in rows(t, "SELECT date FROM holidays WHERE date BETWEEN %s AND %s", first, last)}
    ds = (first + timedelta(days=i) for i in range((last - first).days + 1))
    return [d for d in ds if d.weekday() < 5 and d not in off]


def month_end(start):
    y, m = (start.year + start.month // 12, start.month % 12 + 1)
    return date(y, m, min(start.day, calendar.monthrange(y, m)[1])) - timedelta(days=1)


def before_cutoff(t, day, now=None):
    """20:00:00 itself still counts as on time."""
    now = (now or clock.now()).replace(microsecond=0)
    return now <= at(day - timedelta(days=1), setting(t, "cutoff"))


def available_credit(t, hid):
    """Money we hold for this household that is not already promised to a planned meal."""
    promised = scalar(t, """SELECT coalesce(sum(price_paise),0) FROM meals WHERE household_id=%s AND kind='paid'
        AND status IN ('planned','confirmed','ready','picked_up','needs_backup')""", hid)
    pending = scalar(t, "SELECT coalesce(sum(credit_used_paise),0) FROM subscriptions WHERE household_id=%s AND status='pending_payment'", hid)
    return max(0, ledger.credit_balance(t, "customer_advance", hid) - int(promised) - int(pending))


def quote(t, hid, cook_id, address_id, start, member_ids=None, exclude_conflicts=False):
    c = cooks.get(t, cook_id)
    a = accounts.address(t, hid, address_id)
    if not cooks.near(c, a, setting(t, "radius_km")):
        raise AppError("OUTSIDE_AREA", "That address is too far from this cook.", 422)
    ms = accounts.members(t, hid, member_ids)
    if not ms:
        raise AppError("NO_MEMBERS", "Add the people who will eat first.", 422)
    if not before_cutoff(t, start):
        raise AppError("CUTOFF_PASSED", "It is too late to start on that day. Choose a later one.")
    end = month_end(start)
    days = working_days(t, start, end)
    menu = cooks.dishes_for(t, [cook_id], days)
    conflicts = [(m, d) for d in days if menu.get((cook_id, d)) for m in ms if not cooks.choose(menu[(cook_id, d)], m["diet"])[0]]
    skip = {(m["id"], d) for m, d in conflicts}
    plan = [(m["id"], d) for d in days for m in ms if (m["id"], d) not in skip]
    price = cooks.price(t, cook_id)
    total = price * len(plan)
    credit = min(total, available_credit(t, hid))
    return {"cook": c["kitchen"], "start": start, "end": end, "price_paise": price, "meals": len(plan), "total_paise": total,
            "credit_paise": credit, "to_pay_paise": total - credit,
            "conflicts": [{"member_id": m["id"], "name": m["name"], "date": d} for m, d in conflicts],
            "_plan": plan, "_skip": sorted(skip), "_members": [m["id"] for m in ms]}


def subscribe(t, hid, cook_id, address_id, start, member_ids=None, exclude_conflicts=False):
    accounts.lock_household(t, hid)
    q = quote(t, hid, cook_id, address_id, start, member_ids)
    if q["conflicts"] and not exclude_conflicts:
        x = q["conflicts"][0]
        raise AppError("DIET_CONFLICT", f"{x['name']} cannot eat the dish on {x['date']:%d %b}. Leave those days out, or choose another cook.", 422, conflicts=q["conflicts"])
    if not q["_plan"]:
        raise AppError("DIET_CONFLICT", "This cook has no safe meals for you this month.", 422)
    if one(t, "SELECT 1 AS x FROM meals WHERE member_id=ANY(%s) AND date BETWEEN %s AND %s AND status<>'cancelled' LIMIT 1", q["_members"], q["start"], q["end"]):
        raise AppError("ALREADY_SUBSCRIBED", "Someone here already has lunch booked on those days.")
    reserve(t, cook_id, q["_plan"])
    now = clock.now()
    sid = scalar(t, """INSERT INTO subscriptions (household_id,cook_id,address_id,price_paise,status,start_date,end_date,total_paise,
        credit_used_paise,member_ids,hold_expires_at,created_at) VALUES (%s,%s,%s,%s,'pending_payment',%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                 hid, cook_id, address_id, q["price_paise"], q["start"], q["end"], q["total_paise"], q["credit_paise"],
                 q["_members"], now + timedelta(minutes=setting(t, "hold_minutes")), now)
    with t.cursor() as cur:
        cur.executemany("""INSERT INTO meals (subscription_id,household_id,member_id,date,cook_id,address_id,sub_price_paise,price_paise,
            cook_price_paise,status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        [(sid, hid, m, d, cook_id, address_id, q["price_paise"], q["price_paise"], q["price_paise"], s)
                         for s, pairs in (("held", q["_plan"]), ("skipped", q["_skip"])) for m, d in pairs])
    out = {k: v for k, v in q.items() if not k.startswith("_")} | {"subscription_id": sid}
    if q["to_pay_paise"] == 0:
        activate(t, sid)
        return out | {"status": "active", "payment": None}
    return out | {"status": "pending_payment", "payment": money.create_payment(t, sid, hid, q["to_pay_paise"])}


def reserve(t, cook_id, plan):
    """All of the order or none of it. Rows are locked in date order; the database also checks the limit."""
    need = {}
    for _, d in plan:
        need[d] = need.get(d, 0) + 1
    cooks.ensure_days(t, [cook_id], sorted(need))
    for cd in rows(t, "SELECT * FROM cook_days WHERE cook_id=%s AND date=ANY(%s) ORDER BY date FOR UPDATE", cook_id, list(need)):
        if cd["out"] or cd["reserved"] + cd["standby"] + cd["freed"] + need[cd["date"]] > cd["limit"]:
            raise AppError("CAPACITY_FULL", f"This cook does not have room for your whole order on {cd['date']:%d %b}.")
    with t.cursor() as cur:
        cur.executemany("UPDATE cook_days SET reserved=reserved+%s WHERE cook_id=%s AND date=%s", [(n, cook_id, d) for d, n in sorted(need.items())])


def activate(t, sid):
    t.execute("UPDATE subscriptions SET status='active', hold_expires_at=NULL WHERE id=%s", (sid,))
    t.execute("UPDATE meals SET status='planned' WHERE subscription_id=%s AND status='held'", (sid,))
    tomorrow = clock.today() + timedelta(days=1)
    if clock.now() >= at(clock.today(), "20:05") and one(t, "SELECT 1 AS x FROM meals WHERE subscription_id=%s AND date=%s AND status='planned'", sid, tomorrow):
        orders.confirm_day(t, tomorrow)  # paid after the nightly run


def expire(t, sid):
    s = one(t, "SELECT * FROM subscriptions WHERE id=%s FOR UPDATE", sid)
    if s["status"] != "pending_payment":
        return False
    ms = rows(t, "UPDATE meals SET status='cancelled' WHERE subscription_id=%s AND status='held' RETURNING cook_id,date", sid)
    t.execute("UPDATE meals SET status='cancelled' WHERE subscription_id=%s AND status='skipped'", (sid,))
    orders.release(t, ms, to=None)
    t.execute("UPDATE subscriptions SET status='expired' WHERE id=%s", (sid,))
    return True


def expire_holds(t):
    ids = rows(t, "SELECT id FROM subscriptions WHERE status='pending_payment' AND hold_expires_at<%s ORDER BY id", clock.now())
    t.execute("UPDATE subscriptions SET status='ended' WHERE status='active' AND end_date<%s", (clock.today(),))
    return sum(expire(t, r["id"]) for r in ids)


def _own(t, hid, sid):
    accounts.lock_household(t, hid)
    s = one(t, "SELECT * FROM subscriptions WHERE id=%s AND household_id=%s", sid, hid)
    if not s:
        raise not_found("subscription")
    return s


def _meals(t, sid, day, member_ids=None):
    return rows(t, """SELECT * FROM meals WHERE subscription_id=%s AND date=%s AND status IN ('planned','confirmed')
        AND (%s::bigint[] IS NULL OR member_id=ANY(%s)) ORDER BY id FOR UPDATE""", sid, day, member_ids, member_ids)


def late_skips_left(t, hid, day):
    used = scalar(t, "SELECT count(*) FROM late_skips WHERE household_id=%s AND date_trunc('month',date)=date_trunc('month',%s::date)", hid, day)
    return max(0, setting(t, "late_skips_per_month") - used)


def skip(t, hid, sid, day, member_ids=None):
    _own(t, hid, sid)
    orders._lock(t, day)
    ms = _meals(t, sid, day, member_ids)
    if not ms:
        raise AppError("NOTHING_TO_SKIP", "There is no lunch to skip on that day.")
    kind = "free"
    if not before_cutoff(t, day):
        again = one(t, "SELECT 1 AS x FROM late_skips WHERE household_id=%s AND date=%s", hid, day)
        closed = clock.now() >= at(day, setting(t, "late_skip_deadline"))
        if closed or not (again or late_skips_left(t, hid, day)):
            why = "Late skips closed at " + setting(t, "late_skip_deadline") if closed else "You have used this month's late skips"
            raise AppError("CUTOFF_PASSED", f"{why}, and your cook has already shopped. You can send the meal somewhere else instead.", 409, offer="redirect")
        kind = "late"
        t.execute("INSERT INTO late_skips VALUES (%s,%s) ON CONFLICT DO NOTHING", (hid, day))
        for m in ms:
            _, cook = ledger.split(t, m["cook_price_paise"])
            ledger.post(t, f"meal:{m['id']}:late_skip", "late_skip", [("goodwill", None, cook), ("cook_payable", m["cook_id"], -cook)])
    _drop(t, ms)
    return {"status": "accepted", "kind": kind, "meals": len(ms), "credit_paise": sum(m["price_paise"] for m in ms), "late_skips_left": late_skips_left(t, hid, day)}


def _drop(t, ms):
    from . import delivery
    orders.release(t, ms)
    t.execute("UPDATE meals SET status='skipped' WHERE id=ANY(%s)", ([m["id"] for m in ms],))
    delivery.sync_routes(t, {m["route_id"] for m in ms if m["route_id"]})


def pause(t, hid, sid, first, last):
    """Only days still before their cutoff are paused, so a pause never uses up late skips by surprise."""
    s = _own(t, hid, sid)
    if last < first:
        raise AppError("BAD_DATES", "The last day must be on or after the first.", 422)
    n = credit = 0
    kept = []
    for d in working_days(t, max(first, s["start_date"], clock.today()), min(last, s["end_date"])):
        ms = _meals(t, sid, d)
        if ms and before_cutoff(t, d):
            orders._lock(t, d)
            _drop(t, ms)
            n, credit = n + len(ms), credit + sum(m["price_paise"] for m in ms)
        elif ms:
            kept.append(d)
    return {"status": "accepted", "meals": n, "credit_paise": credit, "not_changed": kept}


def redirect(t, hid, sid, day, address_id):
    from . import delivery
    _own(t, hid, sid)
    a = accounts.address(t, hid, address_id)
    ms = rows(t, "SELECT * FROM meals WHERE subscription_id=%s AND date=%s AND status IN ('planned','confirmed','ready') FOR UPDATE", sid, day)
    if not ms:
        raise AppError("TOO_LATE", "That meal is already on its way or finished.")
    for cid in {m["cook_id"] for m in ms}:
        if not cooks.near(cooks.get(t, cid, False), a, setting(t, "radius_km")):
            raise AppError("OUTSIDE_AREA", "That address is too far from your cook.", 422)
    t.execute("UPDATE meals SET address_id=%s WHERE id=ANY(%s)", (address_id, [m["id"] for m in ms]))
    delivery.sync_routes(t, {m["route_id"] for m in ms if m["route_id"]})
    return {"status": "accepted", "meals": len(ms), "address": a["label"]}


def cancel(t, hid, sid):
    s = _own(t, hid, sid)
    if s["status"] == "pending_payment":
        expire(t, sid)
        return {"status": "expired", "refund_paise": 0}
    if s["status"] != "active":
        raise AppError("NOT_ACTIVE", "That subscription is not active.")
    ms = [m for m in rows(t, "SELECT * FROM meals WHERE subscription_id=%s AND status IN ('planned','confirmed') ORDER BY date,id FOR UPDATE", sid) if before_cutoff(t, m["date"])]
    orders.release(t, ms, to=None)
    t.execute("UPDATE meals SET status='cancelled' WHERE id=ANY(%s)", ([m["id"] for m in ms],))
    t.execute("UPDATE subscriptions SET status='cancelled' WHERE id=%s", (sid,))
    return {"status": "cancelled", "meals": len(ms), "refund_paise": money.refund(t, hid, available_credit(t, hid))}


def add_holiday(t, day, name):
    if not before_cutoff(t, day):
        raise AppError("CUTOFF_PASSED", "Cooks have already shopped for that day.")
    orders._lock(t, day)
    t.execute("INSERT INTO holidays VALUES (%s,%s) ON CONFLICT DO NOTHING", (day, name))
    ms = rows(t, "SELECT * FROM meals WHERE date=%s AND status IN ('planned','confirmed','needs_backup') ORDER BY id FOR UPDATE", day)
    orders.release(t, [m for m in ms if m["status"] != "needs_backup"])
    t.execute("UPDATE meals SET status='skipped' WHERE id=ANY(%s)", ([m["id"] for m in ms],))
    return {"meals_credited": len(ms)}
