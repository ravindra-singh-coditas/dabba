"""What Rahul's team sees and does."""
from datetime import date

from psycopg.types.json import Jsonb

from . import cooks, ledger
from .core import DEFAULTS, AppError, audit, clock, not_found, notify, one, rows, rupees, scalar, setting


def today(t, day):
    st = {r["status"]: r["n"] for r in rows(t, "SELECT status, count(*) n FROM meals WHERE date=%s GROUP BY status", day)}
    live = sum(n for s, n in st.items() if s not in ("skipped", "cancelled", "held"))
    return {"date": day, "now": clock.now(), "meals": live, "by_status": st,
            "alerts": rows(t, "SELECT * FROM alerts WHERE status='open' ORDER BY act_by NULLS LAST, id"),
            "cooks": rows(t, """SELECT c.id,c.kitchen,c.status,coalesce(d."limit",c.default_limit) AS "limit",coalesce(d.reserved,0) AS reserved,
                coalesce(d.standby,c.default_standby) AS standby,coalesce(d.freed,0) AS freed,coalesce(d.out,false) AS out,d.confirmed_at,d.ready_at
                FROM cooks c LEFT JOIN cook_days d ON d.cook_id=c.id AND d.date=%s ORDER BY c.kitchen""", day),
            "routes": rows(t, """SELECT r.id,u.name AS rider,r.last_seen_at,count(s.id) stops,count(s.done_at) done FROM routes r JOIN users u ON u.id=r.rider_id
                LEFT JOIN stops s ON s.route_id=r.id WHERE r.date=%s GROUP BY r.id,u.name ORDER BY r.id""", day),
            "waiting_for_rider": rows(t, """SELECT c.id AS cook_id,c.kitchen,count(*) meals FROM meals m JOIN cooks c ON c.id=m.cook_id
                WHERE m.date=%s AND m.route_id IS NULL AND m.status IN ('confirmed','ready') GROUP BY c.id ORDER BY c.kitchen""", day),
            "riders": rows(t, "SELECT id,name FROM users WHERE role='rider' ORDER BY name")}


def resolve_alert(t, actor, alert_id, reason):
    audit(t, actor, "resolve_alert", f"alert:{alert_id}", reason)
    if not one(t, "UPDATE alerts SET status='resolved' WHERE id=%s RETURNING id", alert_id):
        raise not_found("alert")


def unplaced(t, day):
    return rows(t, """SELECT m.id, m.status, c.kitchen AS from_cook, split_part(mb.name,' ',1) AS name FROM meals m JOIN cooks c ON c.id=m.cook_id
        JOIN members mb ON mb.id=m.member_id WHERE m.date=%s AND m.status IN ('needs_backup','unfulfilled') ORDER BY m.id""", day)


def credit(t, actor, household_id, amount, reason):
    ledger.require_positive(amount)
    payer = scalar(t, "SELECT payer_id FROM households WHERE id=%s", household_id)
    if not payer:
        raise not_found("household")
    audit(t, actor, "credit", f"household:{household_id}", reason, amount)
    n = scalar(t, "SELECT max(id) FROM audit_log")
    ledger.post(t, f"credit:{n}", "goodwill_credit", [("goodwill", None, amount), ("customer_advance", household_id, -amount)])
    notify(t, payer, f"opscredit:{n}", f"Dabba added {rupees(amount)} to your credit.")


def review_cook(t, actor, cook_id, approve, reason):
    c = cooks.get(t, cook_id, False)
    if approve and (not c["licence_no"] or not c["licence_expiry"] or c["licence_expiry"] < clock.today()):
        raise AppError("LICENCE_NEEDED", "Add a food licence that is still valid before approving this cook.", 422)
    audit(t, actor, "approve_cook" if approve else "suspend_cook", f"cook:{cook_id}", reason)
    t.execute("UPDATE cooks SET status=%s WHERE id=%s", ("approved" if approve else "suspended", cook_id))


def change_setting(t, actor, key, value, reason):
    if key not in DEFAULTS:
        raise not_found("setting")
    old = DEFAULTS[key]
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if (isinstance(old, bool) != isinstance(value, bool)) or not (type(value) is type(old) or (num(old) and num(value))):
        raise AppError("BAD_VALUE", "That value is the wrong type for this setting.", 422)
    if num(value) and value < 0 or key.endswith("_bp") and value > 10000:
        raise AppError("BAD_VALUE", "That value is out of range.", 422)
    if isinstance(value, str):
        try:
            h, m = map(int, value.split(":"))
            assert 0 <= h < 24 and 0 <= m < 60
        except (ValueError, AssertionError):
            raise AppError("BAD_VALUE", "Use a time such as 20:00.", 422)
    audit(t, actor, "change_setting", f"{key}={value}", reason)
    t.execute("INSERT INTO settings VALUES (%s,%s) ON CONFLICT (key) DO UPDATE SET value=excluded.value", (key, Jsonb(value)))


def settings(t):
    return {k: setting(t, k) for k in DEFAULTS}
