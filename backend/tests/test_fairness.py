"""Compensation, trials, referrals and discovery."""
from conftest import *
from test_money import total


# ---- compensation and fault
def late_meal(w, **k):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    rider, r = w.serve(JUN1, c, **k)
    return c, u, rider, w.meals(date=JUN1)[0]


def set_times(w, drop, **k):
    """Deliver one meal with exact times, as recorded on the day."""
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    rider, r = w.route(JUN1, c)
    cols = ",".join(f"{x}=%s" for x in k)
    run(lambda t: t.execute(f"UPDATE meals SET {cols} WHERE date=%s", (*k.values(), JUN1)))
    w.time(JUN1, drop)
    w.send(rider, w.event(rider, "dropped", stop_id=w.stops(r, "drop")[0]["id"]))
    return c, u, rider, q("SELECT * FROM incidents")[0]


def test_tc_promo_05_kitchen_late(w):
    c, u, rider, i = set_times(w, "13:20", slot_at=at(JUN1, "11:30"), rider_arrived_at=at(JUN1, "11:28"), ready_at=at(JUN1, "12:05"), handed_over_at=at(JUN1, "12:05"), planned_travel_min=75)
    assert (i["credit_paise"], i["cook_share_paise"], i["rider_share_paise"]) == (3000, 3000, 0)
    assert w.bal("customer_advance", u["household_id"]) == 21 * 12000 + 3000 and w.bal("cook_payable", c) == 10200 - 3000


def test_tc_promo_06_both_late(w):
    assert fairness.shares(3000, 10, 30, 0) == (750, 2250, 0)
    _, _, rider, i = set_times(w, "13:30", slot_at=at(JUN1, "11:30"), rider_arrived_at=at(JUN1, "12:00"), ready_at=at(JUN1, "11:40"), handed_over_at=at(JUN1, "12:00"), planned_travel_min=90)
    assert (i["cook_share_paise"], i["rider_share_paise"]) == (750, 2250) and w.bal("rider_recoverable", rider) == -2250


def test_tc_promo_07_no_evidence(w):
    c, _, rider, i = set_times(w, "13:20", slot_at=at(JUN1, "11:30"), ready_at=at(JUN1, "12:05"))
    assert (i["dabba_share_paise"], i["cook_share_paise"], i["rider_share_paise"]) == (3000, 0, 0)


def test_tc_promo_08_dispute(w):
    c, u, rider, i = set_times(w, "13:20", slot_at=at(JUN1, "11:30"), rider_arrived_at=at(JUN1, "11:28"), ready_at=at(JUN1, "12:05"), handed_over_at=at(JUN1, "12:05"), planned_travel_min=75)
    n = val("SELECT count(*) FROM journal")
    w.time(D(2), "10:00")
    uid = val("SELECT user_id FROM cooks WHERE id=%s", c)
    d = run(fairness.dispute, uid, c, i["id"], "Food was ready")["dispute_id"]
    run(fairness.decide, w.ops, d, True, "Photo shows it was ready")
    assert w.bal("cook_payable", c) == 10200 and val("SELECT count(*) FROM journal") == n + 1
    assert w.bal("customer_advance", u["household_id"]) == 21 * 12000 + 3000
    w.time(D(4), "14:00")
    refused("TOO_LATE", fairness.dispute, uid, c, i["id"], "Again")


def test_tc_promo_09_wrong_meal(w):
    c, u = w.cook(), w.customer(JAIN)
    w.subscribe(u, c)
    w.serve(JUN1, c)
    r = run(fairness.report, u["household_id"], w.meals(date=JUN1)[0]["id"], "wrong")
    assert r["credit_paise"] == 12000 and w.bal("customer_advance", u["household_id"]) == 22 * 12000
    assert w.bal("cook_payable", c) == 0 and val("SELECT sum(amount_paise) FROM journal_lines WHERE account='commission'") == 0
    assert q("SELECT kind FROM alerts WHERE kind='critical'")


def test_very_late_is_full_credit(w):
    c, u, rider, m = late_meal(w, drop="13:46")
    assert q("SELECT credit_paise FROM incidents")[0]["credit_paise"] == 12000 and total() == 0


# ---- trials and referrals
def claim(w, u, c, day=JUN1, method="a@upi"):
    return run(growth.claim_trial, dict(u), u["members"][0], c, u["address"], day, method)


def test_tc_promo_01_repeat_trial(w):
    c, a, b = w.cook(), w.customer(), w.customer()
    assert claim(w, a, c)["status"] == "granted"
    e = refused("TRIAL_USED", growth.claim_trial, dict(b), b["members"][0], c, b["address"], JUN1, "A@upi ")
    assert e.extra["offer"] == "subscribe"


def test_tc_promo_02_flatmate(w):
    c, a, b = w.cook(), w.customer(text="Flat 4, Lake View"), w.customer(text="flat 4 lake view")
    claim(w, a, c)
    assert claim(w, b, c, method="b@upi")["status"] == "review"
    cid = val("SELECT id FROM trial_claims WHERE status='review'")
    run(growth.review_trial, w.ops, cid, True, "Spoke to both")
    assert len(w.meals(kind="trial", status="planned")) == 2


def test_tc_promo_03_trial_cost(w):
    c, u = w.cook(), w.customer()
    claim(w, u, c)
    w.serve(JUN1, c)
    assert w.bal("customer_advance", u["household_id"]) == 0 and w.bal("cook_payable", c) == 10200
    assert val("SELECT sum(amount_paise) FROM journal_lines WHERE account='promotion'") == 10200


def test_tc_promo_04_referral(w):
    run(ops.change_setting, w.ops, "referral_enabled", True, "Testing")
    c, a = w.cook(), w.customer()
    code = val("SELECT referral_code FROM users WHERE id=%s", a["id"])
    b, me = w.customer(referral=code), w.customer(referral=code)
    w.subscribe(a, c, method="a@upi")
    w.subscribe(b, c, method="b@upi")
    w.subscribe(me, c, method="a@upi")  # same payment method as the referrer
    for i, d in enumerate((1, 2, 3, 4, 7, 8), 1):
        w.serve(D(d), c)
        paid = 10000 if i >= 5 else 0
        assert w.bal("customer_advance", b["household_id"]) == (22 - i) * 12000 + paid
        assert w.bal("customer_advance", a["household_id"]) == (22 - i) * 12000 + paid
        assert w.bal("customer_advance", me["household_id"]) == (22 - i) * 12000


# ---- discovery
def test_tc_disc_01_nearby(w):
    near = w.cook(km=2)
    w.cook("Far", km=14)
    w.cook("Farther", km=30)
    u = w.customer()
    assert [c["cook_id"] for c in run(growth.search, u["household_id"], u["address"])["cooks"]] == [near]


def test_tc_disc_02_diet_and_room(w):
    w.cook("NoJain", dishes=[("Onion curry", [], False)])
    w.cook("Small", limit=2)
    u = w.customer(ANY, ANY, JAIN)
    assert run(growth.search, u["household_id"], u["address"])["cooks"] == []
    w.cook("Good", limit=3)
    assert len(run(growth.search, u["household_id"], u["address"])["cooks"]) == 1


def test_tc_disc_03_new_cooks_visible(w):
    cs = [w.cook(f"C{i}") for i in range(12)]
    fill_ratings({c: [4] * 20 for c in cs[:9]}, w)
    u = w.customer()
    res = run(growth.search, u["household_id"], u["address"])["cooks"]
    assert len(res) == 10 and sum(c["new"] for c in res) == 2 and all(c["cook_id"] in cs[9:] for c in res if c["new"])


def fill_ratings(by_cook, w):
    u = w.customer()
    def go(t):
        for c, stars in by_cook.items():
            for s in stars:
                t.execute("""WITH m AS (INSERT INTO meals (household_id,member_id,date,cook_id,address_id,sub_price_paise,price_paise,cook_price_paise,status)
                    VALUES (%s,%s,'2026-01-01'::date - (SELECT count(*)::int FROM meals),%s,%s,1,1,1,'delivered') RETURNING id)
                    INSERT INTO ratings SELECT id,%s,%s,NULL,now() FROM m""", (u["household_id"], u["members"][0], c, u["address"], c, s))
    run(go)


def test_tc_disc_04_one_perfect_rating(w):
    a, b = w.cook("A"), w.cook("B")
    fill_ratings({a: [5], b: [5] * 140 + [4] * 60}, w)
    s, _ = run(cooks.scores)
    assert s[b][0] > s[a][0]


def test_tc_disc_05_only_real_meals(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    run(subs.skip, u["household_id"], sid, D(2))
    refused("NOT_DELIVERED", growth.rate, u["household_id"], w.meals(date=D(2))[0]["id"], 5)
    w.serve(JUN1, c)
    m = w.meals(date=JUN1)[0]["id"]
    run(growth.rate, u["household_id"], m, 5)
    refused("ALREADY_RATED", growth.rate, u["household_id"], m, 1)


def test_tc_disc_06_rider_delay(w):
    c, u, _, i = set_times(w, "13:30", slot_at=at(JUN1, "11:30"), rider_arrived_at=at(JUN1, "12:15"), ready_at=at(JUN1, "11:30"), handed_over_at=at(JUN1, "12:15"), planned_travel_min=75)
    assert i["rider_share_paise"] == 3000
    run(growth.rate, u["household_id"], i["meal_id"], None, 1)
    s, _ = run(cooks.scores)
    assert c not in s and val("SELECT delivery FROM ratings") == 1
