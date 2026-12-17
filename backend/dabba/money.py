"""Payments, refunds, payouts, provider matching and month-end close."""
import csv, hashlib, hmac, io, json, os, secrets
from datetime import date, timedelta

from . import ledger
from .core import DEV, AppError, alert, clock, keyed_hash, not_found, notify, one, rows, rupees, scalar


def _webhook_key():
    k = os.environ.get("DABBA_WEBHOOK_SECRET")
    if not k and not DEV:
        raise RuntimeError("DABBA_WEBHOOK_SECRET must be set outside development")
    return (k or "development-webhook").encode()


def sign(body: bytes):
    return hmac.new(_webhook_key(), body, hashlib.sha256).hexdigest()


def create_payment(t, sid, hid, amount):
    ref = "pay_" + secrets.token_hex(8)
    t.execute("INSERT INTO payments (subscription_id,household_id,amount_paise,status,provider_ref) VALUES (%s,%s,%s,'created',%s)", (sid, hid, amount, ref))
    return {"provider_ref": ref, "amount_paise": amount}


def webhook(t, body: bytes, signature):
    """The provider may send the same message many times, or out of order."""
    from . import subs
    if not hmac.compare_digest(sign(body), signature or ""):
        raise AppError("BAD_SIGNATURE", "Signature does not match.", 401)
    ev = json.loads(body)
    p = one(t, "SELECT * FROM payments WHERE provider_ref=%s", ev["provider_ref"])
    if not p:
        raise not_found("payment")
    t.execute("SELECT id FROM households WHERE id=%s FOR UPDATE", (p["household_id"],))
    p = one(t, "SELECT * FROM payments WHERE id=%s FOR UPDATE", p["id"])
    if p["status"] == "captured":
        return {"status": "already_recorded"}
    if ev["type"] == "payment.failed":
        t.execute("UPDATE payments SET status='failed' WHERE id=%s", (p["id"],))
        subs.expire(t, p["subscription_id"])
        return {"status": "failed"}
    if ev["type"] != "payment.captured" or ev.get("amount_paise") != p["amount_paise"]:
        alert(t, "payment", f"payment:{p['id']}", "A payment does not match its invoice", payment_id=p["id"])
        return {"status": "needs_review"}
    t.execute("UPDATE payments SET status='captured', method_fp=%s, captured_at=%s WHERE id=%s",
              (keyed_hash(ev["method"]) if ev.get("method") else None, clock.now(), p["id"]))
    ledger.post(t, f"payment:{p['id']}", "payment", [("gateway_clearing", None, p["amount_paise"]), ("customer_advance", p["household_id"], -p["amount_paise"])])
    s = one(t, "SELECT status FROM subscriptions WHERE id=%s FOR UPDATE", p["subscription_id"])
    if s["status"] == "pending_payment":
        subs.activate(t, p["subscription_id"])
        return {"status": "active"}
    refund(t, p["household_id"], p["amount_paise"], p["id"])  # paid after the 10-minute hold had gone
    notify(t, scalar(t, "SELECT payer_id FROM households WHERE id=%s", p["household_id"]), f"latepay:{p['id']}", "Your payment arrived after the booking expired, so we are refunding it.")
    return {"status": "refunded"}


def refund(t, hid, amount, only_payment=None):
    """Return money to the payments it came from, newest first. Anything left over stays as credit."""
    left = amount
    for p in rows(t, """SELECT p.*, p.amount_paise - coalesce((SELECT sum(amount_paise) FROM refunds r WHERE r.payment_id=p.id),0)::bigint AS room
            FROM payments p WHERE household_id=%s AND status='captured' AND (%s::bigint IS NULL OR id=%s) ORDER BY captured_at DESC, id DESC FOR UPDATE OF p""", hid, only_payment, only_payment):
        n = min(left, p["room"])
        if n <= 0:
            continue
        rid = scalar(t, "INSERT INTO refunds (payment_id,household_id,amount_paise,provider_ref,created_at) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                     p["id"], hid, n, "rfnd_" + secrets.token_hex(8), clock.now())
        ledger.post(t, f"refund:{rid}", "refund", [("customer_advance", hid, n), ("gateway_clearing", None, -n)])
        left -= n
    return amount - left


def pay_cooks(t, week_end):
    """One payout per cook per week. A cook who owes more than they earned is carried forward, never charged."""
    if week_end.weekday() != 6 or week_end >= clock.today():
        raise AppError("BAD_WEEK", "A payout week ends on a Sunday that has passed.", 422)
    total = n = 0
    for c in rows(t, "SELECT id,user_id FROM cooks ORDER BY id FOR UPDATE"):
        due = ledger.credit_balance(t, "cook_payable", c["id"], week_end)
        pay = max(0, min(due, ledger.credit_balance(t, "cook_payable", c["id"])))
        if not due:
            continue
        pid = scalar(t, """INSERT INTO payouts (cook_id,week_end,amount_paise,carried_paise,created_at) VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING RETURNING id""", c["id"], week_end, pay, min(due, 0), clock.now())
        if pid and pay:
            ledger.post(t, f"payout:{pid}", "payout", [("cook_payable", c["id"], pay), ("bank", None, -pay)])
            notify(t, c["user_id"], f"payout:{pid}", f"{rupees(pay)} is on its way to you for the week ending {week_end:%d %b}.")
            total, n = total + pay, n + 1
    return {"payouts": n, "amount_paise": total}


def settle(t, lines):
    """Match the provider's settlement report. lines: [{provider_ref, amount_paise, fee_paise}]."""
    matched = 0
    for l in lines:
        ref, amt, fee = l["provider_ref"], l["amount_paise"], l.get("fee_paise", 0)
        refund_ = amt < 0
        x = one(t, f"SELECT * FROM {'refunds' if refund_ else 'payments'} WHERE provider_ref=%s FOR UPDATE", ref)
        ok = x and abs(amt) == x["amount_paise"] and (refund_ or x["status"] == "captured")
        if ok:
            if not x["settled_at"]:
                t.execute(f"UPDATE {'refunds' if refund_ else 'payments'} SET settled_at=%s WHERE id=%s", (clock.now(), x["id"]))
                ledger.post(t, f"settle:{ref}", "settlement", [("bank", None, amt - fee), ("gateway_fees", None, fee), ("gateway_clearing", None, -amt)])
            matched += 1
        else:
            t.execute("""INSERT INTO recon_exceptions (kind,provider_ref,amount_paise,fee_paise,created_at) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                      ("amount_differs" if x else "not_in_ledger", ref, amt, fee, clock.now()))
    return {"matched": matched} | unsettled(t)


def unsettled(t):
    """Payments and refunds the provider has not settled after three days."""
    old = clock.now() - timedelta(days=3)
    for x in rows(t, """SELECT provider_ref, amount_paise FROM payments WHERE status='captured' AND settled_at IS NULL AND captured_at<%s
            UNION ALL SELECT provider_ref, -amount_paise FROM refunds WHERE settled_at IS NULL AND created_at<%s""", old, old):
        t.execute("INSERT INTO recon_exceptions (kind,provider_ref,amount_paise,created_at) VALUES ('not_settled',%s,%s,%s) ON CONFLICT DO NOTHING", (x["provider_ref"], x["amount_paise"], clock.now()))
    t.execute("""UPDATE recon_exceptions e SET status='resolved', note='Settled later' WHERE kind='not_settled' AND status='open' AND
        (EXISTS (SELECT 1 FROM payments p WHERE p.provider_ref=e.provider_ref AND settled_at IS NOT NULL)
         OR EXISTS (SELECT 1 FROM refunds r WHERE r.provider_ref=e.provider_ref AND settled_at IS NOT NULL))""")
    n = scalar(t, "SELECT count(*) FROM recon_exceptions WHERE status='open'")
    if n:
        alert(t, "reconciliation", f"recon:{clock.today()}", f"{n} payment records do not match", count=n)
    return {"open_exceptions": n}


def resolve_exception(t, actor, exc_id, reason, household_id=None):
    """Give unknown money to the customer it belongs to, or record why it needs no entry."""
    from .core import audit
    e = one(t, "SELECT * FROM recon_exceptions WHERE id=%s AND status='open' FOR UPDATE", exc_id)
    if not e:
        raise not_found("exception")
    audit(t, actor, "resolve_exception", f"exception:{exc_id}", reason, e["amount_paise"])
    if household_id:
        if e["kind"] != "not_in_ledger" or e["amount_paise"] <= 0:
            raise AppError("NOT_ALLOWED", "Only money missing from the books can be given to a customer.", 422)
        if not one(t, "SELECT 1 AS x FROM households WHERE id=%s", household_id):
            raise not_found("household")
        ledger.post(t, f"exception:{exc_id}", "recovered_payment", [("bank", None, e["amount_paise"] - e["fee_paise"]), ("gateway_fees", None, e["fee_paise"]),
                                                                  ("customer_advance", household_id, -e["amount_paise"])])
    t.execute("UPDATE recon_exceptions SET status='resolved', note=%s WHERE id=%s", (reason, exc_id))


def _until(month):
    return (month.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def checks(t, month):
    """Every reason the month cannot close. An empty list means the books tally."""
    end, bad = _until(month), []
    if scalar(t, "SELECT coalesce(sum(amount_paise),0) FROM journal_lines"):
        bad.append("Total debits do not equal total credits.")
    if scalar(t, "SELECT count(*) FROM journal_lines WHERE account IN ('customer_advance','cook_payable','rider_recoverable') AND party IS NULL"):
        bad.append("Some entries do not say which customer, cook or rider they belong to.")
    neg = rows(t, "SELECT party FROM journal_lines WHERE account='customer_advance' GROUP BY party HAVING sum(amount_paise)>0")
    if neg:
        bad.append(f"{len(neg)} customers have been charged more than they paid.")
    clearing = int(scalar(t, "SELECT coalesce(sum(amount_paise),0) FROM journal_lines WHERE account='gateway_clearing'"))
    waiting = int(scalar(t, """SELECT coalesce((SELECT sum(amount_paise) FROM payments WHERE status='captured' AND settled_at IS NULL),0)
        - coalesce((SELECT sum(amount_paise) FROM refunds WHERE settled_at IS NULL),0)"""))
    if clearing != waiting:
        bad.append(f"Provider money is off by {rupees(abs(clearing - waiting))}.")
    n = scalar(t, "SELECT count(*) FROM recon_exceptions WHERE status='open'")
    if n:
        bad.append(f"{n} payment records do not match the provider.")
    n = scalar(t, """SELECT count(*) FROM meals m WHERE status='delivered' AND date<=%s
        AND NOT EXISTS (SELECT 1 FROM journal j WHERE j.ref='meal:'||m.id||':charge')""", end)
    if n:
        bad.append(f"{n} delivered meals were never charged.")
    n = scalar(t, """SELECT count(*) FROM journal j LEFT JOIN meals m ON j.ref='meal:'||m.id||':charge'
        WHERE j.kind='meal' AND (m.id IS NULL OR m.status<>'delivered')""")
    if n:
        bad.append(f"{n} charges have no delivered meal.")
    n = scalar(t, "SELECT count(*) FROM meals WHERE date<=%s AND status IN ('planned','confirmed','ready','picked_up','needs_backup')", end)
    if n:
        bad.append(f"{n} meals are still open.")
    return bad


def summary(t, month):
    first, last = month.replace(day=1), _until(month)
    acc = {r["account"]: int(r["moved"]) for r in rows(t, """SELECT account, sum(amount_paise) moved FROM journal_lines l JOIN journal j ON j.id=l.journal_id
        WHERE entry_date BETWEEN %s AND %s GROUP BY account""", first, last)}
    closing = {r["account"]: int(r["b"]) for r in rows(t, "SELECT account, sum(amount_paise) b FROM journal_lines l JOIN journal j ON j.id=l.journal_id WHERE entry_date<=%s GROUP BY account", last)}
    return {"month": first, "closed": bool(one(t, "SELECT 1 AS x FROM periods WHERE month=%s", first)), "movement_paise": acc, "closing_paise": closing,
            "difference_paise": sum(closing.values()), "problems": checks(t, month)}


def close(t, actor, month):
    month = month.replace(day=1)
    t.execute("LOCK TABLE periods IN EXCLUSIVE MODE")
    if one(t, "SELECT 1 AS x FROM periods WHERE month=%s", month):
        raise AppError("PERIOD_CLOSED", "That month is already closed.")
    if clock.today() <= _until(month):
        raise AppError("NOT_OVER", "The month has not finished yet.")
    bad = checks(t, month)
    if bad:
        raise AppError("BOOKS_DO_NOT_TALLY", "The month cannot close yet. " + " ".join(bad), 409, problems=bad)
    t.execute("INSERT INTO periods VALUES (%s,%s,%s)", (month, clock.now(), actor))
    return summary(t, month)


def export_csv(t, month):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["entry", "date", "type", "source", "account", "party", "debit_rupees", "credit_rupees"])
    f = lambda p: f"{p // 100}.{p % 100:02d}"
    for r in rows(t, """SELECT j.id,j.entry_date,j.kind,j.ref,l.account,l.party,l.amount_paise a FROM journal j JOIN journal_lines l ON l.journal_id=j.id
            WHERE entry_date BETWEEN %s AND %s ORDER BY j.id,l.id""", month.replace(day=1), _until(month)):
        w.writerow([r["id"], r["entry_date"], r["kind"], r["ref"], r["account"], r["party"] or "", f(r["a"]) if r["a"] > 0 else "", f(-r["a"]) if r["a"] < 0 else ""])
    return out.getvalue()
