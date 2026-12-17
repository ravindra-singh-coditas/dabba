"""Scheduled work. Each run is keyed by job and date, so repeating it changes nothing."""
from datetime import timedelta

from psycopg.types.json import Jsonb

from . import cooks, delivery, money, orders, subs
from .core import alert, at, clock, one, rows, run, setting


def unconfirmed(t, day):
    n = 0
    for c in rows(t, """SELECT c.id,c.kitchen,d.reserved FROM cook_days d JOIN cooks c ON c.id=d.cook_id
            WHERE d.date=%s AND d.reserved>0 AND d.confirmed_at IS NULL AND NOT d.out ORDER BY c.id""", day):
        alert(t, "unconfirmed", f"unconfirmed:{c['id']}:{day}", f"{c['kitchen']} has not confirmed", day=day,
              act_by=at(day, "09:00"), meals=c["reserved"], cook_id=c["id"], actions=["call", "reassign"])
        n += 1
    return {"unconfirmed": n}


def _tomorrow(t, day, fn):
    nxt = day + timedelta(days=1)
    return fn(t, nxt) if subs.is_working_day(t, nxt) else {"skipped": "not a working day"}


# name: (time, which weekdays or None for every day, function(t, today))
DAILY = {
    "create_orders": ("20:05", None, lambda t, d: _tomorrow(t, d, orders.confirm_day)),
    "coverage_evening": ("20:15", None, lambda t, d: _tomorrow(t, d, orders.coverage)),
    "cooks_confirmed": ("08:30", None, unconfirmed),
    "coverage_morning": ("09:00", None, orders.coverage),
    "match_provider": ("06:00", None, lambda t, d: money.unsettled(t)),
    "pay_cooks": ("10:00", (1,), lambda t, d: money.pay_cooks(t, d - timedelta(days=d.weekday() + 1))),
    "menu_reminder": ("18:00", (4,), lambda t, d: cooks.remind_menus(t, d)),
}


def run_daily(name, day):
    """Work and its record are saved together, so a crash leaves nothing half done."""
    def go(t):
        t.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 11))", (f"{name}:{day}",))
        done = one(t, "SELECT result FROM job_runs WHERE job=%s AND key=%s", name, str(day))
        if done:
            return done["result"] | {"already_done": True}
        res = DAILY[name][2](t, day) or {}
        t.execute("INSERT INTO job_runs VALUES (%s,%s,%s,%s)", (name, str(day), clock.now(), Jsonb(res)))
        return res
    return run(go)


def tick():
    """Run whatever is due. Yesterday is included, so a short outage near midnight loses nothing."""
    now, out = clock.now(), {}
    due = []
    for day in (now.date() - timedelta(days=1), now.date()):
        for name, (hhmm, weekdays, _) in DAILY.items():
            when = at(day, hhmm)
            fresh = now - when < timedelta(hours=12 if name in ("create_orders", "coverage_evening") else 24)
            if (weekdays is None or day.weekday() in weekdays) and when <= now and fresh:
                due.append((when, name, day))
    for _, name, day in sorted(due):
        r = run_daily(name, day)
        if not r.get("already_done"):
            out[name] = r
    out["holds_expired"] = run(subs.expire_holds)
    if at(now.date(), "11:00") <= now <= at(now.date(), "13:30"):
        out["watch"] = run(delivery.watch, now.date())
    return out
