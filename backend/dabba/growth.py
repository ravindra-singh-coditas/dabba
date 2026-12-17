"""Finding cooks, ratings, free trials and referrals."""
from datetime import timedelta

from psycopg.errors import UniqueViolation

from . import accounts, cooks, ledger, orders, subs
from .core import AppError, alert, audit, clock, keyed_hash, km, not_found, notify, one, rows, scalar, setting


def search(t, hid, address_id, member_ids=None, start=None, limit=10):
    """Filter by area, diet and room. Then rank, keeping places for new cooks."""
    a = accounts.address(t, hid, address_id)
    ms = accounts.members(t, hid, member_ids)
    if not ms:
        raise AppError("NO_MEMBERS", "Add the people who will eat first.", 422)
    if not start:
        start = clock.today() + timedelta(days=1)
        while not (subs.before_cutoff(t, start) and subs.is_working_day(t, start)):
            start += timedelta(days=1)
    days = subs.working_days(t, start, subs.month_end(start))
    radius = setting(t, "radius_km")
    sc, mean = cooks.scores(t)
    cs = [c for c in rows(t, "SELECT c.* FROM cooks c WHERE status='approved' AND EXISTS (SELECT 1 FROM cook_prices p WHERE p.cook_id=c.id) ORDER BY id") if cooks.near(c, a, radius)]
    ids = [c["id"] for c in cs]
    menu = cooks.dishes_for(t, ids, days)
    full = {r["cook_id"] for r in rows(t, 'SELECT DISTINCT cook_id FROM cook_days WHERE cook_id=ANY(%s) AND date=ANY(%s) AND (out OR reserved+standby+freed+%s>"limit")', ids, days, len(ms))}
    strict = [m for m in ms if cooks.restricted(m["diet"])]
    found = []
    for c in cs:
        if c["id"] in full or c["default_limit"] - c["default_standby"] < len(ms):
            continue
        known = [menu[(c["id"], d)] for d in days if menu.get((c["id"], d))]
        if strict and not known or not all(cooks.choose(ds, m["diet"])[0] for ds in known for m in ms):
            continue
        s, n, avg = sc.get(c["id"], (mean, 0, 0))
        found.append({"cook_id": c["id"], "kitchen": c["kitchen"], "km": round(km(c["lat"], c["lon"], a["lat"], a["lon"]), 1),
                      "price_paise": cooks.price(t, c["id"]), "rating": round(avg, 1) if n else None, "ratings": n,
                      "new": n < setting(t, "new_cook_ratings"), "next_dish": known[0][0]["name"] if known else None, "_s": s})
    ranked = rank(found, setting(t, "new_cook_places"), clock.today().toordinal())
    return {"start": start, "cooks": [{k: v for k, v in c.items() if k != "_s"} for c in ranked[:limit]], "total": len(ranked)}


def rank(found, places, turn=0):
    """Best first. In every 10 results, up to `places` go to new cooks, who take turns from day to day."""
    old = sorted((c for c in found if not c["new"]), key=lambda c: (-c["_s"], c["km"], c["cook_id"]))
    new = sorted((c for c in found if c["new"]), key=lambda c: c["cook_id"])
    if new:
        new = new[turn % len(new):] + new[:turn % len(new)]
    out = []
    while old or new:
        slots = {3, 7, 9, 5, 1} if places >= 5 else set([3, 7, 9, 5][:places])
        for i in range(10):
            src = new if (i in slots and new) or not old else old
            if not src:
                break
            out.append(src.pop(0))
    return out


def rate(t, hid, meal_id, food=None, delivery=None):
    m = one(t, "SELECT * FROM meals WHERE id=%s AND household_id=%s", meal_id, hid)
    if not m:
        raise not_found("meal")
    if m["status"] != "delivered":
        raise AppError("NOT_DELIVERED", "You can rate a meal once it has been delivered.")
    if not any(isinstance(x, int) and 1 <= x <= 5 for x in (food, delivery)) or any(x is not None and not (isinstance(x, int) and 1 <= x <= 5) for x in (food, delivery)):
        raise AppError("BAD_RATING", "Give 1 to 5 stars for the food, the delivery, or both.", 422)
    if not one(t, "INSERT INTO ratings VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING meal_id", meal_id, m["cook_id"], food, delivery, clock.now()):
        raise AppError("ALREADY_RATED", "You have already rated this meal.")


# ---- free trial: one meal, one person, once
def claim_trial(t, user, member_id, cook_id, address_id, day, method):
    hid = user["household_id"]
    accounts.lock_household(t, hid)
    accounts.members(t, hid, [member_id])
    a = accounts.address(t, hid, address_id)
    if not (method or "").strip():
        raise AppError("METHOD_NEEDED", "Confirm a payment method. You will not be charged.", 422)
    fp = keyed_hash(method.strip().lower())
    used = AppError("TRIAL_USED", "The free trial has already been used. You can start a monthly plan instead.", 409, offer="subscribe")
    if one(t, "SELECT 1 AS x FROM subscriptions WHERE household_id=%s AND status IN ('active','ended','cancelled')", hid) \
            or one(t, "SELECT 1 AS x FROM trial_claims WHERE status<>'refused' AND (phone_hash=%s OR method_fp=%s)", user["phone_hash"], fp) \
            or one(t, "SELECT 1 AS x FROM payments WHERE method_fp=%s", fp):
        raise used
    if not cooks.near(cooks.get(t, cook_id), a, setting(t, "radius_km")):
        raise AppError("OUTSIDE_AREA", "That address is too far from this cook.", 422)
    same = one(t, "SELECT 1 AS x FROM trial_claims WHERE status<>'refused' AND address_hash=%s", a["text_hash"])
    try:
        with t.transaction():
            cid = scalar(t, """INSERT INTO trial_claims (user_id,phone_hash,method_fp,address_hash,status,cook_id,member_id,address_id,date,created_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""", user["id"], user["phone_hash"], fp, a["text_hash"], "review" if same else "granted", cook_id, member_id, address_id, day, clock.now())
    except UniqueViolation:
        raise used
    if same:
        alert(t, "trial_review", f"trial:{cid}", "Trial at an address that already had one. A flatmate, or a repeat?", claim_id=cid)
        return {"status": "review", "message": "We are checking this with our team and will tell you soon."}
    return {"status": "granted", "meal_id": _book_trial(t, cid, day)}


def _book_trial(t, claim_id, day):
    c = one(t, "SELECT c.*, u.id uid, h.id hid FROM trial_claims c JOIN users u ON u.id=c.user_id JOIN households h ON h.payer_id=u.id WHERE c.id=%s", claim_id)
    if not subs.before_cutoff(t, day) or not subs.is_working_day(t, day):
        raise AppError("CUTOFF_PASSED", "Choose a later working day for the trial.")
    diet = accounts.members(t, c["hid"], [c["member_id"]])[0]["diet"]
    if not cooks.choose(cooks.dishes_for(t, [c["cook_id"]], [day]).get((c["cook_id"], day)), diet)[0]:
        raise AppError("DIET_CONFLICT", "This cook has no safe dish for you that day.", 422)
    subs.reserve(t, c["cook_id"], [(c["member_id"], day)])
    mid = scalar(t, """INSERT INTO meals (kind,household_id,member_id,date,cook_id,address_id,sub_price_paise,price_paise,cook_price_paise,status)
        VALUES ('trial',%s,%s,%s,%s,%s,0,0,%s,'planned') RETURNING id""", c["hid"], c["member_id"], day, c["cook_id"], c["address_id"], cooks.price(t, c["cook_id"]))
    t.execute("UPDATE trial_claims SET meal_id=%s, date=%s WHERE id=%s", (mid, day, claim_id))
    return mid


def review_trial(t, actor, claim_id, approve, reason):
    c = one(t, "SELECT * FROM trial_claims WHERE id=%s AND status='review' FOR UPDATE", claim_id)
    if not c:
        raise not_found("trial request")
    audit(t, actor, "approve_trial" if approve else "refuse_trial", f"trial:{claim_id}", reason)
    t.execute("UPDATE trial_claims SET status=%s WHERE id=%s", ("granted" if approve else "refused", claim_id))
    t.execute("UPDATE alerts SET status='resolved' WHERE dedupe=%s", (f"trial:{claim_id}",))
    day = c["date"]
    if approve:
        while not (subs.before_cutoff(t, day) and subs.is_working_day(t, day)):
            day += timedelta(days=1)
        _book_trial(t, claim_id, day)
    notify(t, c["user_id"], f"trial:{claim_id}", f"Your free lunch is booked for {day:%d %b}." if approve else "We could not approve a free trial. You can start a monthly plan instead.")


# ---- referrals, off until Q10 is answered
def referral_check(t, hid):
    if not setting(t, "referral_enabled"):
        return
    u = one(t, "SELECT u.* FROM users u JOIN households h ON h.payer_id=u.id WHERE h.id=%s FOR UPDATE OF u", hid)
    if not u["referred_by"] or u["referral_paid_at"]:
        return
    if scalar(t, "SELECT count(*) FROM meals WHERE household_id=%s AND kind='paid' AND status='delivered'", hid) < setting(t, "referral_after_meals"):
        return
    other = scalar(t, "SELECT id FROM households WHERE payer_id=%s", u["referred_by"])
    same = one(t, "SELECT 1 AS x FROM payments a JOIN payments b ON a.method_fp=b.method_fp WHERE a.household_id=%s AND b.household_id=%s", hid, other)
    t.execute("UPDATE users SET referral_paid_at=%s WHERE id=%s", (clock.now(), u["id"]))
    if same:
        return  # both accounts pay from the same place: a self-referral
    amt = setting(t, "referral_credit_paise")
    ledger.post(t, f"referral:{u['id']}", "referral", [("promotion", None, 2 * amt), ("customer_advance", hid, -amt), ("customer_advance", other, -amt)])
