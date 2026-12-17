"""Accounts, cooks and subscriptions."""
from concurrent.futures import ThreadPoolExecutor

from conftest import *


def both(fns):
    with ThreadPoolExecutor(len(fns)) as ex:
        fs = [ex.submit(f) for f in fns]
        out = []
        for f in fs:
            try:
                out.append(f.result())
            except core.AppError as e:
                out.append(e.code)
        return out


def test_tc_acc_01_one_payer(w):
    c, u = w.cook(), w.customer(ANY, ANY, ANY)
    s = run(subs.subscribe, u["household_id"], c, u["address"], JUN1)
    assert s["meals"] == 66 and s["total_paise"] == 66 * 12000
    assert q("SELECT household_id,amount_paise FROM payments") == [{"household_id": u["household_id"], "amount_paise": 66 * 12000}]


def test_tc_acc_02_allergy_protects(w):
    c = w.cook(dishes={D(1): [("Peanut usal", ["peanut"], True)], D(2): [("Dal", [], True)]})
    u = w.customer(ANY, PEANUT, ANY)
    e = refused("DIET_CONFLICT", subs.subscribe, u["household_id"], c, u["address"], JUN1)
    assert [(x["member_id"], x["date"]) for x in e.extra["conflicts"]] == [(u["members"][1], D(1))]
    w.subscribe(u, c, exclude_conflicts=True)
    assert w.meals(member_id=u["members"][1], date=D(1))[0]["status"] == "skipped"
    assert w.meals(member_id=u["members"][0], date=D(1))[0]["status"] == "planned"
    assert w.day(c, D(1))["reserved"] == 2


def test_tc_acc_03_allergy_added_mid_month(w):
    pea = ("Peanut usal", ["peanut"], True)
    menu = {D(n): [("Dal", [], True)] for n in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14)} | {D(3): [pea], D(9): [pea]}
    c = w.cook(dishes=menu)
    backup = w.cook("Farah", standby=5, dishes={D(3): [("Khichdi", [], True)]})
    u = w.customer()
    sid = w.subscribe(u, c)
    before = {m["date"]: m for m in w.meals(subscription_id=sid)}
    run(accounts.set_diet, u["household_id"], u["members"][0], PEANUT)
    after = {m["date"]: m for m in w.meals(subscription_id=sid)}
    assert after[D(3)]["cook_id"] == backup and after[D(9)]["status"] == "unfulfilled"
    assert all(after[d] == before[d] for d in before if d not in (D(3), D(9)))
    assert run(subs.available_credit, u["household_id"]) == 12000


def test_tc_acc_04_outside_area(w):
    c, u = w.cook(), w.customer()
    a = run(accounts.add_address, u["household_id"], "Far", "Another city", 19.5, 73.8)
    assert a["deliverable"] is False
    refused("OUTSIDE_AREA", subs.subscribe, u["household_id"], c, a["id"], JUN1)
    sid = w.subscribe(u, c)
    refused("OUTSIDE_AREA", subs.redirect, u["household_id"], sid, JUN1, a["id"])


def test_tc_acc_05_roles_are_separate(w, api):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    r1, route = w.route(JUN1, c)
    r2 = w.staff("rider")
    for path in ("/household", "/subscriptions", "/ops/today", "/finance/periods/2027-06", "/cooks/me"):
        res = api("GET", path, r1)
        assert res.status_code == 403 and set(res.json()) == {"error", "message"}
    assert api("GET", "/riders/me/route", r2, date="2027-06-01").json()["routes"] == []
    stop = w.stops(route, "drop")[0]["id"]
    res = api("POST", "/delivery-events:batch", r2, {"events": [w.event(r2, "dropped", stop_id=stop)]}).json()
    assert res["results"][0]["status"] == "rejected" and w.meals(date=JUN1)[0]["status"] == "confirmed"
    assert api.client.get("/household").status_code == 401
    # another customer's data is invisible too
    other, sid = w.customer(), q("SELECT id FROM subscriptions")[0]["id"]
    assert api("POST", f"/subscriptions/{sid}/cancel", other).status_code == 404


def test_every_route_names_its_roles():
    from fastapi.routing import APIRoute
    from dabba.api import app
    routes = [r for r in app.routes if isinstance(r, APIRoute)]
    assert len(routes) > 40 and all(getattr(r.endpoint, "roles", None) for r in routes)
    assert {r.path for r in routes if r.endpoint.roles == ("public",)} == {"/auth/otp", "/auth/verify", "/webhooks/payments", "/health", "/dev/clock", "/"}


def test_sign_in_limits(api):
    c = api.client
    code = c.post("/auth/otp", json={"phone": "9811111111"}).json()["dev_code"]
    wrong = "000000" if code != "000000" else "111111"
    assert c.post("/auth/otp", json={"phone": "9811111111"}).status_code == 429
    for _ in range(5):
        assert c.post("/auth/verify", json={"phone": "9811111111", "code": wrong, "name": "A"}).status_code == 401
    assert c.post("/auth/verify", json={"phone": "9811111111", "code": code, "name": "A"}).json()["error"] == "CODE_EXPIRED"
    code = run(lambda t: (t.execute("DELETE FROM otps"), accounts.request_otp(t, "9811111112"))[1])["dev_code"]
    assert c.post("/auth/verify", json={"phone": "9811111112", "code": code, "name": "A", "role": "ops"}).status_code == 403


def test_idempotency_key(w, api):
    u = w.customer()
    body = {"name": "Ravi", "diet": ANY}
    a, b = (api("POST", "/household/members", u, body, key="k1") for _ in range(2))
    assert a.json() == b.json() and val("SELECT count(*) FROM members") == 2
    assert api("POST", "/household/members", u, {**body, "name": "X"}, key="k1").json()["error"] == "KEY_REUSED"


# ---- cooks
def test_tc_cook_01_last_meal(w):
    for round_ in range(8):
        c = w.cook(f"C{round_}", limit=1)
        us = [w.customer() for _ in range(2)]
        res = both([lambda u=u: run(subs.subscribe, u["household_id"], c, u["address"], JUN1) for u in us])
        assert sum(r == "CAPACITY_FULL" for r in res) == 1, res
        assert w.day(c, JUN1)["reserved"] == 1
    c = w.cook("Full", limit=40)
    run(subs.reserve, c, [(0, JUN1)] * 39)
    res = both([lambda: run(subs.reserve, c, [(0, JUN1)])] * 2)
    assert sorted(map(str, res)) == ["CAPACITY_FULL", "None"] and w.day(c, JUN1)["reserved"] == 40


def test_reservation_storm(w):
    """Twenty buyers at once for seven seats, many times over."""
    for i in range(25):
        c = w.cook(f"S{i}", limit=7, menu=False)
        res = both([lambda: run(subs.reserve, c, [(0, JUN1)])] * 20)
        assert res.count(None) == 7 and w.day(c, JUN1)["reserved"] == 7


def test_tc_cook_02_whole_household(w):
    c, u = w.cook(limit=2), w.customer(ANY, ANY, ANY)
    refused("CAPACITY_FULL", subs.subscribe, u["household_id"], c, u["address"], JUN1)
    assert not val("SELECT coalesce(sum(reserved),0) FROM cook_days") and not val("SELECT count(*) FROM meals")


def test_tc_cook_03_limit_lowered(w):
    c = w.cook(limit=30)
    b = w.cook("Farah", standby=10)
    for _ in range(10):
        w.subscribe(w.customer(ANY, ANY, ANY), c)
    res = run(orders.set_day, c, D(3), 25)
    assert res == {"moved": 5, "unplaced": 0}
    assert len(w.meals(cook_id=c, date=D(3))) == 25 and w.day(c, D(3))["reserved"] == 25 and w.day(b, D(3))["reserved"] == 5


def test_tc_cook_04_price_rises(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    w.serve(JUN1, c)
    w.time(D(10), "10:00")
    run(cooks.set_price, c, 14000)
    w.serve(D(11), c)
    assert {m["price_paise"] for m in w.meals(subscription_id=sid)} == {12000}
    assert w.bal("cook_payable", c) == 2 * 10200
    w.time(D(28), "10:00")
    w.menu(c, weeks=[D(28), date(2027, 7, 5)])
    assert run(subs.quote, u["household_id"], c, u["address"], date(2027, 7, 1))["price_paise"] == 14000


def test_tc_cook_05_untagged_dish(w):
    c = w.cook(menu=False)
    e = refused("DISH_UNTAGGED", cooks.publish_menu, c, date(2027, 5, 31), [{"date": JUN1, "name": "Mystery curry", "jain": False}])
    assert "Mystery curry" in e.message and not q("SELECT * FROM dishes")


def test_tc_cook_06_menu_reminder(w):
    c = w.cook(menu=False)
    w.menu(c, weeks=[date(2027, 5, 31)])
    w.time(D(4), "18:00")
    jobs.tick()
    assert "next week" in q("SELECT text FROM notifications")[0]["text"]
    assert q("SELECT kind FROM alerts WHERE kind='menu_missing'")


def test_tc_cook_07_cannot_cook(w, api):
    c, b = w.cook(), w.cook("Farah", standby=30)
    for _ in range(10):
        w.subscribe(w.customer(ANY, ANY, ANY), c)
    w.nightly(JUN1)
    w.time(JUN1, "07:00")
    uid = val("SELECT user_id FROM cooks WHERE id=%s", c)
    assert api("POST", "/cooks/me/days/2027-06-01/cannot-cook", uid).json() == {"moved": 30, "unplaced": 0}
    assert len(w.meals(cook_id=b, date=JUN1)) == 30 and w.day(c, JUN1)["reserved"] == 0


def test_tc_cook_08_unapproved_hidden(w):
    c, u = w.cook(approve=False), w.customer()
    assert run(growth.search, u["household_id"], u["address"])["cooks"] == []
    refused("NOT_FOUND", subs.subscribe, u["household_id"], c, u["address"], JUN1)


def test_tc_cook_09_own_price(w, api):
    c, u = w.cook(), w.customer()
    uid = val("SELECT user_id FROM cooks WHERE id=%s", c)
    assert api("PUT", "/cooks/me/price", uid, {"price_paise": 15000}).status_code == 200
    assert run(subs.quote, u["household_id"], c, u["address"], JUN1)["price_paise"] == 15000


# ---- subscriptions
def test_tc_sub_01_cutoff(w):
    c = w.cook()
    for sec, kind in ((-1, "free"), (0, "free"), (1, "late")):
        u = w.customer()
        w.time(date(2027, 5, 31), "10:00")
        sid = w.subscribe(u, c)
        w.time(date(2027, 5, 31), "20:00", sec)
        assert run(subs.skip, u["household_id"], sid, JUN1)["kind"] == kind


def test_tc_sub_02_late_skip(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    w.nightly(JUN1)
    w.time(JUN1, "06:30")
    before = w.bal("customer_advance", u["household_id"])
    r = run(subs.skip, u["household_id"], sid, JUN1)
    assert r["kind"] == "late" and r["late_skips_left"] == 1
    assert w.bal("customer_advance", u["household_id"]) == before and w.bal("cook_payable", c) == 10200
    assert val("SELECT sum(amount_paise) FROM journal_lines WHERE account='goodwill'") == 10200
    assert run(subs.available_credit, u["household_id"]) == 12000


def test_tc_sub_03_allowance_used(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    for d in (D(1), D(2)):
        w.time(d, "06:30")
        run(subs.skip, u["household_id"], sid, d)
    w.time(D(3), "06:30")
    e = refused("CUTOFF_PASSED", subs.skip, u["household_id"], sid, D(3))
    assert e.extra["offer"] == "redirect" and w.meals(subscription_id=sid, date=D(3))[0]["status"] == "planned"
    w.time(D(4), "08:00")
    refused("CUTOFF_PASSED", subs.skip, u["household_id"], sid, D(4))


def test_tc_sub_04_pause(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    r = run(subs.pause, u["household_id"], sid, D(3), D(8))
    assert r["meals"] == 4 and r["credit_paise"] == 48000
    assert [m["date"] for m in w.meals(subscription_id=sid, status="skipped")] == [D(3), D(4), D(7), D(8)]


def test_tc_sub_05_redirect(w):
    c, u = w.cook(), w.customer()
    b = run(accounts.add_address, u["household_id"], "Other office", "5 Second Road", 18.525, 73.86)["id"]
    sid = w.subscribe(u, c)
    run(subs.redirect, u["household_id"], sid, D(2), b)
    assert [m["address_id"] for m in w.meals(subscription_id=sid)][:4] == [u["address"], b, u["address"], u["address"]]


def test_tc_sub_06_partial_skip(w):
    c, u = w.cook(), w.customer(ANY, JAIN, ANY)
    sid = w.subscribe(u, c)
    r = run(subs.skip, u["household_id"], sid, JUN1, [u["members"][1]])
    assert r["meals"] == 1 and r["credit_paise"] == 12000
    w.nightly(JUN1)
    n = run(cooks.count_for, c, JUN1)
    assert n["meals"] == 2 and n["jain"] == 0


def test_tc_sub_07_confirmation_twice(w):
    c, u = w.cook(), w.customer()
    s = run(subs.subscribe, u["household_id"], c, u["address"], JUN1)
    w.pay(s["payment"]["provider_ref"], times=3)
    assert w.bal("customer_advance", u["household_id"]) == 22 * 12000 and val("SELECT count(*) FROM journal") == 1
    refused("BAD_SIGNATURE", money.webhook, b"{}", "forged")


def test_tc_sub_08_payment_fails(w):
    c, u = w.cook(), w.customer()
    s = run(subs.subscribe, u["household_id"], c, u["address"], JUN1)
    w.pay(s["payment"]["provider_ref"], ok=False)
    assert val("SELECT status FROM subscriptions") == "expired" and w.day(c, JUN1)["reserved"] == 0
    s = run(subs.subscribe, u["household_id"], c, u["address"], JUN1)
    w.time(date(2027, 5, 31), "10:11")
    jobs.tick()
    assert w.day(c, JUN1)["reserved"] == 0
    assert w.pay(s["payment"]["provider_ref"])["status"] == "refunded"  # paid too late: money goes back
    assert w.bal("customer_advance", u["household_id"]) == 0 and val("SELECT sum(amount_paise) FROM refunds") == 22 * 12000


def test_tc_sub_09_holiday(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    run(subs.add_holiday, D(16), "Festival")
    assert len(w.meals(subscription_id=sid, status="planned")) == 21 and run(subs.available_credit, u["household_id"]) == 12000


def test_cannot_book_twice(w):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    refused("ALREADY_SUBSCRIBED", subs.subscribe, u["household_id"], c, u["address"], JUN1)
