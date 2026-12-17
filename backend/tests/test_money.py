"""Ledger, payouts, refunds and month-end close."""
import random

from conftest import *

JUL = date(2027, 7, 1)


def total():
    return val("SELECT coalesce(sum(amount_paise),0) FROM journal_lines")


def test_tc_mon_01_always_balanced():
    rnd = random.Random(7)
    accounts_ = ["customer_advance", "cook_payable", "commission", "goodwill", "promotion", "gateway_clearing", "bank"]
    def batch(t, base):
        for i in range(500):
            parts = [rnd.randint(1, 10**6) for _ in range(rnd.randint(1, 4))]
            lines = [(rnd.choice(accounts_), rnd.randint(1, 50), p) for p in parts] + [("bank", None, -sum(parts))]
            assert ledger.post(t, f"x:{base + i}", "test", lines)
    for b in range(20):
        run(batch, b * 500)
    assert total() == 0 and val("SELECT count(*) FROM journal") == 10_000
    assert val("SELECT count(*) FROM (SELECT journal_id FROM journal_lines GROUP BY 1 HAVING sum(amount_paise)<>0) x") == 0


def test_database_rejects_bad_entries():
    with pytest.raises(psycopg.errors.RaiseException, match="balance"):
        run(ledger.post, "bad", "test", [("bank", None, 100), ("commission", None, -99)])
    run(ledger.post, "good", "test", [("bank", None, 100), ("commission", None, -100)])
    for sql in ("UPDATE journal_lines SET amount_paise=1", "DELETE FROM journal_lines", "DELETE FROM journal",
                "INSERT INTO journal_lines (journal_id,account,amount_paise) SELECT id,'bank',5 FROM journal"):
        with pytest.raises(psycopg.errors.RaiseException, match="never edited"):
            run(lambda t: t.execute(sql))
    assert run(ledger.post, "good", "test", [("bank", None, 7), ("commission", None, -7)]) is False


def test_tc_mon_02_rounding():
    assert run(ledger.split, 9999) == (1500, 8499)
    assert all(sum(run(ledger.split, p)) == p for p in (1, 3, 333, 12345))


def test_tc_mon_03_undelivered(w):
    c, u = w.cook(), w.customer()
    w.subscribe(u, c)
    w.nightly(JUN1)
    run(fairness.mark_missing, w.ops, w.meals(date=JUN1)[0]["id"], "Never left the kitchen")
    assert w.bal("customer_advance", u["household_id"]) == 22 * 12000 and w.bal("cook_payable", c) == 0


def test_tc_mon_04_payout_twice(w):
    c = w.cook()
    run(ledger.post, "e", "test", [("goodwill", None, 408000), ("cook_payable", c, -408000)])
    w.time(D(8), "10:00")
    for _ in range(2):
        run(money.pay_cooks, D(6))
    jobs.tick()
    assert [p["amount_paise"] for p in q("SELECT * FROM payouts")] == [408000] and w.bal("cook_payable", c) == 0


def test_tc_mon_05_owes_more(w):
    c = w.cook()
    run(ledger.post, "e", "test", [("goodwill", None, 20000), ("cook_payable", c, -20000)])
    run(ledger.post, "o", "test", [("cook_payable", c, 30000), ("goodwill", None, -30000)])
    w.time(D(8), "10:00")
    run(money.pay_cooks, D(6))
    assert [(p["amount_paise"], p["carried_paise"]) for p in q("SELECT * FROM payouts")] == [(0, -10000)]
    run(ledger.post, "n", "test", [("goodwill", None, 50000), ("cook_payable", c, -50000)])
    w.time(D(15), "10:00")
    run(money.pay_cooks, D(13))
    assert q("SELECT amount_paise FROM payouts ORDER BY id DESC")[0]["amount_paise"] == 40000


def settle_all(w, skip=()):
    ls = [{"provider_ref": p["provider_ref"], "amount_paise": p["amount_paise"], "fee_paise": 50} for p in q("SELECT * FROM payments WHERE status='captured'") if p["provider_ref"] not in skip]
    ls += [{"provider_ref": p["provider_ref"], "amount_paise": -p["amount_paise"]} for p in q("SELECT * FROM refunds")]
    return run(money.settle, ls)


def busy_month(w):
    """June with every kind of transaction."""
    c, b = w.cook(), w.cook("Farah", standby=20, price=14000)
    us = [w.customer() for _ in range(5)]
    sids = [w.subscribe(u, c) for u in us]
    tr = w.customer()
    run(growth.claim_trial, dict(tr), tr["members"][0], c, tr["address"], JUN1, "trial@upi")
    w.serve(JUN1, c)                                                     # normal meals and a trial
    w.time(date(2027, 6, 1), "15:00")
    run(subs.skip, us[0]["household_id"], sids[0], D(2))                 # free skip
    w.time(D(2), "06:30")
    run(subs.skip, us[1]["household_id"], sids[1], D(2))                 # late skip
    w.serve(D(2), c, drop="13:20")                                       # late meals
    w.time(D(3), "07:00")
    run(orders.cannot_cook, c, D(3))                                     # dearer backup cook
    w.serve(D(3), b)
    w.time(D(3), "15:00")
    run(fairness.report, us[2]["household_id"], w.meals(date=D(3), household_id=us[2]["household_id"])[0]["id"], "wrong")
    w.nightly(D(4))
    run(fairness.mark_missing, w.ops, w.meals(date=D(4), status="confirmed")[0]["id"], "Lost")
    w.time(D(4), "09:00")
    run(ops.credit, w.ops, us[3]["household_id"], 2500, "Sorry")
    for u, s in zip(us, sids):
        run(subs.cancel, u["household_id"], s)                            # refunds
    for m in w.meals(status="confirmed"):
        run(fairness.mark_missing, w.ops, m["id"], "Day abandoned")
    w.time(D(8), "10:00")
    run(money.pay_cooks, D(6))
    return c, us


def test_tc_mon_06_month_end(w, api):
    busy_month(w)
    settle_all(w)
    refused("NOT_OVER", money.close, w.fin, D(1))
    w.time(JUL, "09:00")
    r = api("POST", "/finance/periods/2027-06/close", w.fin)
    assert r.status_code == 200, r.json()
    s = r.json()
    assert s["problems"] == [] and s["difference_paise"] == 0 and s["closed"]
    paid, back = val("SELECT sum(amount_paise) FROM payments WHERE status='captured'"), val("SELECT sum(amount_paise) FROM refunds")
    fees, out = 50 * val("SELECT count(*) FROM payments WHERE status='captured'"), val("SELECT sum(amount_paise) FROM payouts")
    assert s["closing_paise"]["bank"] == paid - back - fees - out and s["closing_paise"]["gateway_clearing"] == 0
    kinds = {k["kind"] for k in q("SELECT DISTINCT kind FROM journal")}
    assert {"payment", "meal", "late_skip", "compensation", "goodwill_credit", "refund", "payout", "settlement"} <= kinds
    clock.set(at(D(20), "10:00"))  # the month is locked even if a clock were wrong
    with pytest.raises(psycopg.Error, match="period closed"):
        run(ledger.post, "sneaky", "test", [("bank", None, 1), ("commission", None, -1)])


def test_tc_mon_07_provider_disagrees(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    run(subs.cancel, u["household_id"], sid)
    settle_all(w)
    run(money.settle, [{"provider_ref": "pay_unknown", "amount_paise": 264000, "fee_paise": 50}])
    e = q("SELECT * FROM recon_exceptions")
    assert [(x["provider_ref"], x["kind"]) for x in e] == [("pay_unknown", "not_in_ledger")]
    w.time(JUL, "09:00")
    refused("BOOKS_DO_NOT_TALLY", money.close, w.fin, D(1))
    run(money.resolve_exception, w.fin, e[0]["id"], "Customer confirmed by phone", u["household_id"])
    assert w.bal("customer_advance", u["household_id"]) == 264000
    assert run(money.close, w.fin, D(1))["closed"]


def test_tc_mon_08_cancel_mid_month(w):
    c, u = w.cook(), w.customer()
    sid = w.subscribe(u, c)
    for d in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14):
        w.serve(D(d), c)
    w.time(D(14), "19:00")
    assert run(subs.cancel, u["household_id"], sid)["refund_paise"] == 144000
    refused("NOT_ACTIVE", subs.cancel, u["household_id"], sid)
    assert [r["amount_paise"] for r in q("SELECT * FROM refunds")] == [144000] and w.bal("customer_advance", u["household_id"]) == 0


def test_tc_ops_05_export(w, api):
    import csv, io
    busy_month(w)
    settle_all(w)
    w.time(JUL, "09:00")
    screen = api("POST", "/finance/periods/2027-06/close", w.fin).json()
    rs = list(csv.DictReader(io.StringIO(api("GET", "/finance/periods/2027-06/export", w.fin).text)))
    p = lambda s: int(s.replace(".", "")) if s else 0
    sums = {}
    for r in rs:
        sums[r["account"]] = sums.get(r["account"], 0) + p(r["debit_rupees"]) - p(r["credit_rupees"])
    assert sums == screen["movement_paise"] and all(r["source"] for r in rs)
