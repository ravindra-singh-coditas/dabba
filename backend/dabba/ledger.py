"""Double-entry ledger. The database itself rejects unbalanced or edited entries."""
from .core import AppError, clock, one, scalar, setting


def post(t, ref, kind, lines, reverses=None):
    """lines: (account, party, paise). Debit is positive. Posting the same ref twice does nothing."""
    lines = [l for l in lines if l[2]]
    if not lines:
        return False
    row = one(t, """INSERT INTO journal (ref,kind,entry_date,created_at,reverses) VALUES (%s,%s,%s,%s,%s)
                    ON CONFLICT (ref) DO NOTHING RETURNING id""", ref, kind, clock.today(), clock.now(), reverses)
    if not row:
        return False
    with t.cursor() as c:
        c.executemany("INSERT INTO journal_lines (journal_id,account,party,amount_paise) VALUES (%s,%s,%s,%s)",
                      [(row["id"], *l) for l in lines])
    return True


def reverse(t, ref):
    j = one(t, "SELECT id,kind FROM journal WHERE ref=%s", ref)
    if not j:
        return False
    ls = t.execute("SELECT account,party,-amount_paise AS a FROM journal_lines WHERE journal_id=%s", (j["id"],)).fetchall()
    return post(t, f"reverse:{ref}", f"reverse_{j['kind']}", [(l["account"], l["party"], l["a"]) for l in ls], j["id"])


def credit_balance(t, account, party, until=None):
    """What we owe this party. Negative means they owe us."""
    return int(scalar(t, """SELECT coalesce(-sum(l.amount_paise),0) FROM journal_lines l JOIN journal j ON j.id=l.journal_id
        WHERE l.account=%s AND l.party=%s AND (%s::date IS NULL OR j.entry_date<=%s)""", account, party, until, until))


def split(t, price_paise):
    """Commission to the nearest paisa, halves up; the cook gets the remainder."""
    c = (price_paise * setting(t, "commission_bp") + 5000) // 10000
    return c, price_paise - c


def charge_meal(t, m):
    """A delivered meal, the only moment a customer is charged."""
    c, cook = split(t, m["cook_price_paise"])
    if m["kind"] == "trial":
        lines = [("promotion", None, cook), ("cook_payable", m["cook_id"], -cook)]
    else:
        lines = [("customer_advance", m["household_id"], m["price_paise"]),
                 ("goodwill", None, m["cook_price_paise"] - m["price_paise"]),
                 ("cook_payable", m["cook_id"], -cook), ("commission", None, -c)]
    return post(t, f"meal:{m['id']}:charge", "meal", lines)


def require_positive(amount):
    if not isinstance(amount, int) or amount <= 0:
        raise AppError("BAD_AMOUNT", "Enter an amount above zero.", 422)
