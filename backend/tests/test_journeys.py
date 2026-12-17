"""End-to-end journeys, repeatable jobs and privacy."""
import logging

from conftest import *
from test_money import busy_month, settle_all

NUT = [("Peanut usal", ["peanut"], True)]


def test_e2e_01_a_normal_month(w, api):
    c = w.cook()
    w.menu(c, weeks=[date(2027, 6, 28) + timedelta(days=7 * i) for i in range(6)])
    u = w.customer(ANY, JAIN, ANY)
    b = run(accounts.add_address, u["household_id"], "Other office", "9 Third Road", 18.521, 73.857)["id"]
    found = api("GET", "/cooks", u, address_id=u["address"]).json()["cooks"]
    body = {"cook_id": found[0]["cook_id"], "address_id": u["address"], "start": "2027-06-01"}
    s = api("POST", "/subscriptions", u, body).json()
    w.pay(s["payment"]["provider_ref"])
    sid = s["subscription_id"]
    assert api("POST", f"/subscriptions/{sid}/changes", u, {"type": "skip", "date": "2027-06-03"}).json()["credit_paise"] == 36000
    assert api("POST", f"/subscriptions/{sid}/changes", u, {"type": "redirect", "date": "2027-06-04", "address_id": b}).status_code == 200
    for d in run(subs.working_days, JUN1, D(30)):
        if d != D(3):
            w.serve(d, c)
    assert {m["address_id"] for m in w.meals(date=D(4))} == {b}
    w.time(D(30), "15:00")
    r = api("POST", "/subscriptions", u, {**body, "start": "2027-07-01"}).json()
    assert r["total_paise"] - r["to_pay_paise"] == 36000 and val("SELECT count(*) FROM meals WHERE status='delivered'") == 63


def test_e2e_02_the_bad_morning(w):
    a = w.cook(limit=40, dishes=[("Khichdi", [], True)])
    bs = [w.cook(f"B{i}", limit=13, standby=13, km=i, dishes=NUT) for i in (1, 2, 3)]
    for i in range(40):
        w.subscribe(w.customer(PEANUT if i in (5, 20, 33) else ANY), a)
    w.nightly(JUN1)
    w.time(JUN1, "07:00")
    run(orders.cannot_cook, a, JUN1)
    assert len(w.meals(date=JUN1, status="confirmed")) == 37 and len(w.meals(date=JUN1, status="unfulfilled")) == 3
    al = q("SELECT * FROM alerts")
    assert len(al) == 1 and len(al[0]["details"]["unplaced"]) == 3
    assert val("SELECT count(DISTINCT user_id) FROM notifications WHERE text LIKE '%%not be charged%%'") == 3
    assert all(w.day(b, JUN1)["reserved"] <= 13 for b in bs) and val("SELECT count(*) FROM journal WHERE kind='meal'") == 0


def test_e2e_04_who_was_late(w):
    res = {}
    for name, ready, arrive, pick in (("kitchen", "12:30", "11:40", "12:30"), ("rider", "11:20", "12:30", "12:30"), ("third", "12:30", "11:40", "12:30")):
        c, u = w.cook(name), w.customer()
        w.subscribe(u, c, start=D({"kitchen": 1, "rider": 2, "third": 3}[name]))
        day = D({"kitchen": 1, "rider": 2, "third": 3}[name])
        w.nightly(day)
        rider, r = w.route(day, c)
        s = w.stops(r, "pickup")[0]["id"]
        for hhmm, fn in sorted([(ready, lambda: run(cooks.mark_ready, c, day)), (arrive, lambda: w.send(rider, w.event(rider, "arrived", stop_id=s)))], key=lambda x: x[0]):
            w.time(day, hhmm)
            fn()
        w.time(day, pick)
        w.send(rider, w.event(rider, "picked_up", stop_id=s))
        run(lambda t: t.execute("UPDATE meals SET planned_travel_min=50 WHERE date=%s", (day,)))
        w.time(day, "13:20")
        w.send(rider, w.event(rider, "dropped", stop_id=w.stops(r, "drop")[0]["id"]))
        res[name] = (c, u, q("SELECT * FROM incidents ORDER BY id DESC LIMIT 1")[0])
    assert all(i["credit_paise"] == 3000 for _, _, i in res.values())
    assert res["kitchen"][2]["cook_share_paise"] == 3000 and res["rider"][2]["rider_share_paise"] == 3000
    c, _, i = res["third"]
    d = run(fairness.dispute, val("SELECT user_id FROM cooks WHERE id=%s", c), c, i["id"], "Gas delivery was stuck at the gate")
    run(fairness.decide, w.ops, d["dispute_id"], True, "Gate log confirms it")
    assert w.bal("cook_payable", c) == 10200 and val("SELECT sum(amount_paise) FROM journal_lines") == 0


def test_e2e_05_closing_the_books(w):
    busy_month(w)
    lost = q("SELECT provider_ref,amount_paise FROM payments WHERE status='captured' ORDER BY id LIMIT 1")[0]
    settle_all(w, skip={lost["provider_ref"]})
    w.time(date(2027, 7, 1), "06:00")
    jobs.tick()
    e = refused("BOOKS_DO_NOT_TALLY", money.close, w.fin, JUN1)
    assert val("SELECT provider_ref FROM recon_exceptions WHERE status='open'") == lost["provider_ref"]
    run(money.settle, [{**lost, "fee_paise": 50}])
    r = run(money.close, w.fin, JUN1)
    assert r["difference_paise"] == 0 and r["problems"] == []


def test_e2e_06_the_trial_hunter(w):
    c = w.cook()
    flat = "Flat 4, Lake View"
    go = lambda u, m: run(growth.claim_trial, dict(u), u["members"][0], c, u["address"], JUN1, m)
    me = w.customer(text=flat)
    assert go(me, "me@upi")["status"] == "granted"
    refused("TRIAL_USED", growth.claim_trial, dict(me), me["members"][0], c, me["address"], D(2), "new@upi")
    again = w.customer(text="Somewhere else")
    refused("TRIAL_USED", growth.claim_trial, dict(again), again["members"][0], c, again["address"], JUN1, "me@upi")
    sneaky = w.customer(text=flat)
    assert go(sneaky, "third@upi")["status"] == "review"
    mate = w.customer(text=flat)
    assert go(mate, "mate@upi")["status"] == "review"
    ids = [r["id"] for r in q("SELECT id FROM trial_claims WHERE status='review' ORDER BY id")]
    run(growth.review_trial, w.ops, ids[0], False, "Same person, same voice")
    run(growth.review_trial, w.ops, ids[1], True, "A real flatmate")
    assert {m["household_id"] for m in w.meals(kind="trial")} == {me["household_id"], mate["household_id"]}


def snapshot():
    with core.tx() as t:
        ts = [r["tablename"] for r in rows(t, "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'job_runs' ORDER BY 1")]
        return {x: sorted(json.dumps(r, default=str, sort_keys=True) for r in rows(t, f"SELECT * FROM {x}")) for x in ts}


def test_tc_nfr_03_jobs_are_repeatable(w):
    """The work itself is repeated, not just the record that says it is done."""
    a = w.cook(limit=10, dishes={D(1): NUT, D(2): NUT})
    w.cook("B", standby=1, km=1)
    for d in (ANY, PEANUT, PEANUT):
        w.subscribe(w.customer(d), a, exclude_conflicts=True) if d is ANY else w.subscribe(w.customer(d), a, start=D(3))
    run(ledger.post, "owed", "test", [("goodwill", None, 5000), ("cook_payable", a, -5000)])
    when = {"create_orders": date(2027, 5, 31), "coverage_evening": date(2027, 5, 31), "cooks_confirmed": JUN1, "coverage_morning": JUN1, "menu_reminder": D(4), "match_provider": D(7), "pay_cooks": D(8)}
    assert set(when) == set(jobs.DAILY)
    for name, day in when.items():
        clock.set(at(day, jobs.DAILY[name][0]))
        run(jobs.DAILY[name][2], day)
        first = snapshot()
        clock.set(at(day, jobs.DAILY[name][0]) + timedelta(seconds=40))
        run(jobs.DAILY[name][2], day)
        assert snapshot() == first, name
    for fn in (subs.expire_holds, lambda t: delivery.watch(t, D(8))):
        run(fn)
        first = snapshot()
        run(fn)
        assert snapshot() == first


def test_tc_nfr_02_nothing_sensitive_in_logs(w, api):
    seen = []
    class Catch(logging.Handler):
        def emit(self, r):
            if not r.name.startswith(("httpx", "httpcore")):  # the test's own client, not the server
                seen.append(self.format(r))
    catch, root = Catch(), logging.getLogger()
    old = root.level
    root.addHandler(catch)
    root.setLevel(logging.DEBUG)
    try:
        c, u = w.cook(), w.customer(PEANUT, text="77 Secret Street", phone="9877712345")
        s = api("POST", "/subscriptions", u, {"cook_id": c, "address_id": u["address"], "start": "2027-06-01"}).json()
        api("POST", "/dev/pay", u, {"provider_ref": s["payment"]["provider_ref"], "method": "secret@upi"})
        api("PUT", f"/household/members/{u['members'][0]}/diet", u, {"diet": {"allergies": ["peanut", "sesame"], "jain": True}})
        api("GET", "/cooks", u, address_id=u["address"], note="77 Secret Street")
        api("POST", "/subscriptions", u, {"cook_id": "peanut"})
        w.serve(JUN1, c)
        assert api("POST", f"/subscriptions/{s['subscription_id']}/cancel", u).json()["refund_paise"] > 0
    finally:
        root.removeHandler(catch)
        root.setLevel(old)
    text = "\n".join(seen)
    assert "/subscriptions/{id}/cancel" in text  # the log is really being captured
    for secret in ("9877712345", "Secret", "peanut", "sesame", "secret@upi", s["payment"]["provider_ref"]):
        assert secret not in text, secret
    stored = json.dumps({k: v for k, v in snapshot().items() if k in ("users", "members", "addresses", "payments", "otps")})
    assert not any(x in stored for x in ("9877712345", "Secret", "peanut", "secret@upi"))
