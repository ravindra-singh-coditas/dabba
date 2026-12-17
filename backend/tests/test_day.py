"""Daily orders, backup, delivery, boxes and operations."""
from test_core import both
from conftest import *

SAFE = [("Khichdi", [], False)]


def test_tc_ord_01_job_twice(w, monkeypatch):
    c = w.cook(limit=100)
    for _ in range(25):
        w.subscribe(w.customer(ANY, ANY, ANY, ANY), c)
    w.time(date(2027, 5, 31), "20:05")
    real = orders._update_many
    def half(t, sql, data):
        real(t, sql, data[:50])
        raise RuntimeError("crash")
    monkeypatch.setattr(orders, "_update_many", half)
    with pytest.raises(RuntimeError):
        jobs.run_daily("create_orders", date(2027, 5, 31))
    assert not w.meals(date=JUN1, status="confirmed")
    monkeypatch.setattr(orders, "_update_many", real)
    for _ in range(2):
        jobs.run_daily("create_orders", date(2027, 5, 31))
    assert len(w.meals(date=JUN1, status="confirmed")) == len(w.meals(date=JUN1)) == 100


def test_tc_ord_02_backup_diet_and_limit(w):
    a = w.cook(limit=10)
    jn = w.cook("Jaini", limit=2, standby=2, km=0.1)            # nearest, so an easy meal would like it too
    rg = w.cook("Farah", limit=8, standby=8, km=2, dishes=SAFE)
    for d in [ANY] * 8 + [JAIN] * 2:
        w.subscribe(w.customer(d), a)
    w.nightly(JUN1)
    assert run(orders.cannot_cook, a, JUN1) == {"moved": 10, "unplaced": 0}
    jains = q("SELECT m.cook_id FROM meals m WHERE date=%s AND household_id>8", JUN1)
    assert {m["cook_id"] for m in jains} == {jn}
    assert w.day(jn, JUN1)["reserved"] == 2 and w.day(rg, JUN1)["reserved"] == 8


def test_tc_ord_03_no_backup(w):
    a = w.cook(dishes=SAFE)
    w.cook("Nutty", standby=9, dishes=[("Peanut usal", ["peanut"], True)])
    u = w.customer(PEANUT)
    w.subscribe(u, a)
    w.nightly(JUN1)
    w.time(JUN1, "07:00")
    assert run(orders.cannot_cook, a, JUN1) == {"moved": 0, "unplaced": 1}
    assert q("SELECT meals,created_at FROM alerts WHERE kind='backup'")[0]["meals"] == 1
    assert "not be charged" in q("SELECT text FROM notifications WHERE user_id=%s ORDER BY id DESC", u["id"])[0]["text"]
    assert w.bal("customer_advance", u["household_id"]) == 22 * 12000 and run(subs.available_credit, u["household_id"]) == 12000


def test_tc_ord_04_override_cannot_break_diet(w, api):
    a = w.cook(dishes=SAFE)
    nut = w.cook("Nutty", standby=9, dishes=[("Peanut usal", ["peanut"], True)])
    w.subscribe(w.customer(PEANUT), a)
    w.nightly(JUN1)
    run(orders.cannot_cook, a, JUN1)
    m = w.meals(date=JUN1)[0]
    r = api("POST", f"/ops/meals/{m['id']}/reassign", w.ops, {"cook_id": nut, "reason": "Nobody else"})
    assert r.status_code == 422 and r.json()["error"] == "DIET_CONFLICT" and w.meals(date=JUN1)[0]["status"] == "unfulfilled"


def test_tc_ord_05_backup_also_drops_out(w):
    a, b, c = w.cook("A", standby=9), w.cook("B", standby=9, km=0.1), w.cook("C", standby=9, km=3)
    w.subscribe(w.customer(), a)
    w.nightly(JUN1)
    run(orders.cannot_cook, a, JUN1)
    assert w.meals(date=JUN1)[0]["cook_id"] == b
    run(orders.cannot_cook, b, JUN1)
    assert w.meals(date=JUN1)[0]["cook_id"] == c
    assert [(m["from_cook"], m["to_cook"]) for m in q("SELECT * FROM meal_moves ORDER BY id")] == [(a, b), (b, c)]


def test_tc_ord_06_nobody_forgotten(w):
    c = w.cook()
    us = [w.customer() for _ in range(4)]
    sids = [w.subscribe(u, c) for u in us]
    run(subs.skip, us[0]["household_id"], sids[0], JUN1)
    run(subs.pause, us[1]["household_id"], sids[1], JUN1, D(4))
    run(lambda t: t.execute("DELETE FROM meals WHERE subscription_id=%s AND date=%s", (sids[2], JUN1)))  # simulate a lost record
    w.time(date(2027, 5, 31), "20:15")
    jobs.tick()
    a = q("SELECT * FROM alerts WHERE kind='coverage'")
    assert len(a) == 1 and a[0]["details"]["members"] == us[2]["members"]
    assert w.meals(subscription_id=sids[3], date=JUN1)[0]["status"] == "confirmed"


def test_tc_ord_07_standby_not_double_used(w):
    for i in range(4):
        day = D(1 + i)
        a, b = w.cook("A", km=1, limit=4), w.cook("B", km=1, limit=4)
        s = w.cook("S", standby=5, limit=5)
        for c in (a, b):
            w.subscribe(w.customer(ANY, ANY, ANY, ANY), c, start=day)
        res = both([lambda: run(orders.cannot_cook, a, day), lambda: run(orders.cannot_cook, b, day)])
        assert sum(r["moved"] for r in res) == 5 and sum(r["unplaced"] for r in res) == 3, res
        assert w.day(s, day)["reserved"] == 5 and w.day(s, day)["standby"] == 0
        run(lambda t: t.execute("UPDATE cooks SET status='suspended'"))


def test_tc_ord_08_final_count(w, api):
    c = w.cook(limit=40, dishes=[("Pulao", [], False), ("Jain pulao", [], True)])
    u = w.customer(*[ANY] * 27, JAIN, JAIN, JAIN)
    sid = w.subscribe(u, c)
    run(subs.skip, u["household_id"], sid, JUN1, u["members"][:2])
    w.nightly(JUN1)
    w.time(date(2027, 5, 31), "20:15")
    n = api("GET", "/cooks/me/days/2027-06-01", val("SELECT user_id FROM cooks WHERE id=%s", c)).json()
    assert (n["meals"], n["jain"], n["final"]) == (28, 3, True) and n["by_dish"] == {"Pulao": 25, "Jain pulao": 3}
    assert "98000" not in json.dumps(n) and "Road" not in json.dumps(n)


def test_backup_matching_uses_every_seat(w):
    """The only safe cook for one person must not be wasted on someone with other choices."""
    a = w.cook(limit=2)
    near = w.cook("Near", limit=1, standby=1, km=0.1, dishes=[("Khichdi", [], True)])
    w.cook("Far", limit=1, standby=1, km=3, dishes=[("Egg curry", ["egg"], False)])
    w.subscribe(w.customer(ANY), a)
    w.subscribe(w.customer({"allergies": ["egg"], "jain": False}), a)
    w.nightly(JUN1)
    assert run(orders.cannot_cook, a, JUN1) == {"moved": 2, "unplaced": 0}
    assert w.meals(date=JUN1, cook_id=near)[0]["household_id"] == 2


# ---- delivery
def test_tc_del_02_reply_lost(w):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    w.time(JUN1, "11:30")
    rider, r = w.route(JUN1, c)
    ev = w.event(rider, "dropped", stop_id=w.stops(r, "drop")[0]["id"])
    res = w.send(rider, *[ev] * 6)
    assert all(x == res[0] for x in res) and res[0]["status"] == "received"
    assert w.bal("customer_advance", u["household_id"]) == 21 * 12000
    assert len(set(map(str, both([lambda: run(delivery.process, rider, ev)] * 5)))) == 1


def test_tc_del_04_reception(w):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, c)
    w.time(JUN1, "12:30")
    stop = w.stops(r, "drop")[0]["id"]
    bad = w.send(rider, w.event(rider, "dropped", stop_id=stop, place="reception"))[0]
    assert bad["status"] == "rejected" and "name" in bad["message"]
    w.send(rider, w.event(rider, "dropped", stop_id=stop, place="reception", recipient="Leela"))
    assert w.meals(date=JUN1)[0]["left_at"] == "Reception, with Leela"
    assert any("Reception, with Leela" in n["text"] for n in q("SELECT text FROM notifications WHERE user_id=%s", u["id"]))


def test_tc_del_05_two_kitchens(w):
    a, b = w.cook("A"), w.cook("B", km=1)
    for c in (a, a, a, b):
        w.subscribe(w.customer(km=1), c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, a, b)
    stops = run(delivery.route_for, rider, JUN1)["routes"][0]["stops"]
    assert [s["kind"] for s in stops] == ["pickup"] * 2 + ["drop"] * 4
    assert sorted(s["boxes"] for s in stops[:2]) == [1, 3] and [s["planned_at"] for s in stops] == sorted(s["planned_at"] for s in stops)


def test_route_follows_a_backup(w):
    a, b = w.cook("A"), w.cook("B", standby=5)
    w.subscribe(w.customer(), a)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, a)
    run(orders.cannot_cook, a, JUN1)
    assert [s["cook_id"] for s in w.stops(r, "pickup")] == [b]


def test_tc_del_06_box_returns(w):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, c)
    w.time(JUN1, "12:30")
    w.send(rider, w.event(rider, "dropped", stop_id=w.stops(r, "drop")[0]["id"], box_codes=["118"]))
    assert [b["code"] for b in run(delivery.outstanding, u["household_id"])] == ["118"]
    w.time(D(2), "12:30")
    w.send(rider, w.event(rider, "box_returned", box_code="118"))
    assert run(delivery.outstanding, u["household_id"]) == []
    assert q("SELECT holder_type,holder_id FROM boxes") == [{"holder_type": "rider", "holder_id": rider}]


def test_tc_del_07_boxes_pile_up(w):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    for i, d in enumerate((1, 2, 3, 4, 7), 1):
        w.nightly(D(d))
        rider, r = w.route(D(d), c)
        w.time(D(d), "12:30")
        w.send(rider, w.event(rider, "dropped", stop_id=w.stops(r, "drop")[0]["id"], box_codes=[f"B{i}"]))
        assert bool(q("SELECT 1 FROM notifications WHERE dedupe LIKE 'boxes%%'")) == (i >= 3)
        assert bool(q("SELECT 1 FROM alerts WHERE kind='boxes'")) == (i >= 5)
    assert w.bal("customer_advance", u["household_id"]) == 17 * 12000


def test_tc_del_08_wrong_clock(w):
    c = w.cook()
    w.subscribe(w.customer(), c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, c)
    w.time(JUN1, "12:40")
    ev = w.event(rider, "dropped", JUN1, "12:50", stop_id=w.stops(r, "drop")[0]["id"], clock_offset_ms=-20 * 60000)
    w.send(rider, ev)
    m = w.meals(date=JUN1)[0]
    assert m["delivered_at"] == at(JUN1, "12:30") and m["time_adjusted"]


def test_tc_del_09_route_at_risk(w):
    c = w.cook()
    w.subscribe(w.customer(), c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, c)
    run(lambda t: t.execute("UPDATE stops SET planned_at=%s WHERE route_id=%s AND kind='drop'", (at(JUN1, "13:10"), r)))
    w.time(JUN1, "11:30")
    jobs.tick()
    a = q("SELECT * FROM alerts WHERE kind='route_risk'")[0]
    assert "13:10" in a["title"] and a["created_at"] < at(JUN1, "13:00")


def test_late_sync_after_marked_missing(w):
    """Operations gives up on a meal, then the rider's phone finds signal: the drop wins, and money is right."""
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, c)
    w.time(JUN1, "11:30")
    w.send(rider, w.event(rider, "picked_up", stop_id=w.stops(r, "pickup")[0]["id"]))
    ev = w.event(rider, "dropped", JUN1, "12:30", stop_id=w.stops(r, "drop")[0]["id"])
    w.time(JUN1, "14:00")
    m = w.meals(date=JUN1)[0]["id"]
    run(fairness.mark_missing, w.ops, m, "Customer called")
    assert w.bal("rider_recoverable", rider) == -10200 and w.bal("customer_advance", u["household_id"]) == 22 * 12000
    w.send(rider, ev)
    assert w.bal("rider_recoverable", rider) == 0 and w.bal("cook_payable", c) == 10200 and w.bal("customer_advance", u["household_id"]) == 21 * 12000


# ---- operations
def test_tc_ops_01_not_confirmed(w):
    c = w.cook()
    w.subscribe(w.customer(*[ANY] * 30), c)
    w.nightly(JUN1)
    w.time(JUN1, "08:29")
    jobs.tick()
    assert not q("SELECT 1 FROM alerts WHERE kind='unconfirmed'")
    w.time(JUN1, "08:30", 20)
    jobs.tick()
    a = q("SELECT * FROM alerts WHERE kind='unconfirmed'")[0]
    assert a["meals"] == 30 and a["details"]["actions"] == ["call", "reassign"]
    run(cooks.confirm_cooking, c, JUN1)
    assert val("SELECT status FROM alerts WHERE kind='unconfirmed'") == "resolved"


def test_tc_ops_02_late_pickup(w):
    c = w.cook()
    w.subscribe(w.customer(name="Asha"), c)
    w.subscribe(w.customer(name="Dev"), c)
    w.nightly(JUN1)
    w.route(JUN1, c)
    w.time(JUN1, "11:44")
    jobs.tick()
    assert not q("SELECT 1 FROM alerts WHERE kind='late_pickup'")
    w.time(JUN1, "11:50")
    jobs.tick()
    a = q("SELECT * FROM alerts WHERE kind='late_pickup'")[0]["details"]
    assert a["customers"] == ["Asha", "Dev"] and a["delay_minutes"] == 5


def test_tc_ops_03_override_cannot_break_limit(w, api):
    a, full = w.cook(), w.cook("Full", limit=1)
    w.subscribe(w.customer(), full)
    w.subscribe(w.customer(), a)
    w.nightly(JUN1)
    m = w.meals(cook_id=a, date=JUN1)[0]["id"]
    r = api("POST", f"/ops/meals/{m}/reassign", w.ops, {"cook_id": full, "reason": "Please"})
    assert r.status_code == 409 and r.json()["error"] == "CAPACITY_FULL"
    assert w.day(full, JUN1)["reserved"] == 1 and w.meals(id=m)[0]["cook_id"] == a and w.day(a, JUN1)["reserved"] == 1
    with pytest.raises(psycopg.errors.CheckViolation):
        run(lambda t: t.execute("UPDATE cook_days SET reserved=2 WHERE cook_id=%s", (full,)))


def test_tc_ops_04_reason_needed(w, api):
    u = w.customer()
    body = {"household_id": u["household_id"], "amount_paise": 5000}
    assert api("POST", "/ops/credits", w.ops, body).json()["error"] == "REASON_REQUIRED"
    assert api("POST", "/ops/credits", w.ops, {**body, "reason": "Cold food"}).status_code == 200
    a = q("SELECT * FROM audit_log WHERE action='credit'")
    assert len(a) == 1 and (a[0]["actor_id"], a[0]["reason"], a[0]["amount_paise"]) == (w.ops, "Cold food", 5000) and a[0]["at"]
    assert w.bal("customer_advance", u["household_id"]) == 5000


def test_tc_ops_06_one_alert(w):
    a = w.cook()
    w.cook("B", standby=30)
    for _ in range(30):
        w.subscribe(w.customer(), a)
    w.nightly(JUN1)
    run(orders.cannot_cook, a, JUN1)
    assert [(x["kind"], x["meals"]) for x in q("SELECT * FROM alerts")] == [("backup", 30)]
