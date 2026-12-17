"""Compensation, and who pays for it."""
from datetime import timedelta

from . import ledger
from .core import AppError, alert, at, audit, clock, decrypt, not_found, notify, one, rupees, scalar, setting


def shares(amount, kitchen, rider, travel):
    """Split a cost by minutes of delay. Returns (cook, rider, dabba) in paise."""
    total = kitchen + rider + travel
    if total <= 0:
        return 0, 0, amount
    cook = int(amount * kitchen / total + 0.5)
    return cook, amount - cook, 0


def delays(m):
    """(kitchen, rider, travel) minutes, or None if any time we need is missing."""
    if not all((m["slot_at"], m["ready_at"], m["rider_arrived_at"], m["handed_over_at"], m["delivered_at"])) or m["planned_travel_min"] is None:
        return None
    mins = lambda d: max(0.0, d.total_seconds() / 60)
    return (mins(m["ready_at"] - m["slot_at"]), mins(m["rider_arrived_at"] - m["slot_at"]),
            mins(m["delivered_at"] - m["handed_over_at"] - timedelta(minutes=m["planned_travel_min"])))


def assess_late(t, m):
    late = (m["delivered_at"] - at(m["date"], setting(t, "deliver_by"))).total_seconds() / 60
    if late <= 0:
        return
    full = late > setting(t, "late_full_credit_minutes")
    d = delays(m)
    why = (f"{int(late)} min late. Kitchen {d[0]:.0f}, rider {d[1]:.0f}, travel {d[2]:.0f} min." if d
           else f"{int(late)} min late. Some times were not recorded, so Dabba pays.")
    _compensate(t, m, "late", full, d or (0, 0, 0), why)


def _compensate(t, m, kind, full, d, why, critical=False):
    comm, cook_net = ledger.split(t, m["cook_price_paise"])
    ref = f"meal:{m['id']}:{kind}"
    if m["kind"] == "trial":
        credit, base = 0, (cook_net if full else 0)
        head = [("promotion", None, -base)]
    elif full:  # nobody earns from a failed meal
        credit, base = m["price_paise"], cook_net
        head = [("customer_advance", m["household_id"], -credit), ("commission", None, comm), ("goodwill", None, m["price_paise"] - m["cook_price_paise"])]
    else:
        credit = base = (m["price_paise"] * setting(t, "late_credit_bp") + 5000) // 10000
        head = [("customer_advance", m["household_id"], -credit)]
    c, r, own = shares(base, *d)
    rider = scalar(t, "SELECT rider_id FROM routes WHERE id=%s", m["route_id"]) if m["route_id"] else None
    if r and not rider:
        r, own = 0, own + r
    ledger.post(t, ref, "compensation", head + [("cook_payable", m["cook_id"], c), ("rider_recoverable", rider, r), ("goodwill", None, own)])
    t.execute("""INSERT INTO incidents (meal_id,kind,critical,credit_paise,cook_share_paise,rider_share_paise,dabba_share_paise,journal_ref,explanation,at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", (m["id"], kind, critical, credit, c, r, own, ref, why, clock.now()))
    if credit:
        notify(t, scalar(t, "SELECT payer_id FROM households WHERE id=%s", m["household_id"]), f"credit:{ref}", f"Sorry about lunch. We have added {rupees(credit)} to your credit.")
    if c:
        notify(t, scalar(t, "SELECT user_id FROM cooks WHERE id=%s", m["cook_id"]), f"charge:{ref}", f"{rupees(c)} will come off your payout. {why} You can dispute this for {setting(t, 'dispute_hours')} hours.")


def undo(t, meal_id):
    i = one(t, "SELECT * FROM incidents WHERE meal_id=%s", meal_id)
    if i:
        if one(t, "SELECT 1 AS x FROM disputes WHERE incident_id=%s", i["id"]):
            raise AppError("IN_DISPUTE", "That meal has a dispute. Operations must settle it first.")
        if i["journal_ref"]:
            ledger.reverse(t, i["journal_ref"])
        t.execute("DELETE FROM incidents WHERE id=%s", (i["id"],))


def report(t, hid, meal_id, kind):
    m = one(t, "SELECT * FROM meals WHERE id=%s AND household_id=%s FOR UPDATE", meal_id, hid)
    if not m:
        raise not_found("meal")
    if kind not in ("late", "wrong", "missing"):
        raise AppError("BAD_KIND", "Choose late, wrong or missing.", 422)
    i = one(t, "SELECT * FROM incidents WHERE meal_id=%s", meal_id)
    if kind == "late" and i:
        return {"status": "credited", "credit_paise": i["credit_paise"]}
    if kind == "wrong":
        if m["status"] != "delivered" or clock.now() - m["delivered_at"] > timedelta(hours=24):
            raise AppError("TOO_LATE", "Report a wrong meal within 24 hours of delivery.")
        if i and i["kind"] == "wrong":
            return {"status": "credited", "credit_paise": i["credit_paise"]}
        undo(t, meal_id)
        diet = decrypt(scalar(t, "SELECT diet_enc FROM members WHERE id=%s", m["member_id"]))
        risky = bool(diet["allergies"] or diet["jain"])
        _compensate(t, m, "wrong", True, (1, 0, 0), "The customer reported the wrong meal.", risky)
        alert(t, "critical" if risky else "wrong_meal", f"wrong:{m['id']}", "Wrong meal for someone with a diet rule" if risky else "Wrong meal reported",
              day=m["date"], act_by=clock.now(), meals=1, meal_id=m["id"])
        return {"status": "credited", "credit_paise": m["price_paise"]}
    if m["status"] in ("skipped", "cancelled", "unfulfilled", "held"):
        raise AppError("NO_MEAL", "There was no lunch booked for that day.")
    alert(t, "reported", f"reported:{m['id']}", f"A customer says lunch is {kind}", day=m["date"], act_by=clock.now(), meals=1, meal_id=m["id"])
    return {"status": "checking", "credit_paise": 0}


def mark_missing(t, actor, meal_id, reason):
    """The meal never arrived. The customer is not charged; a cook who did their part is still paid."""
    m = one(t, "SELECT * FROM meals WHERE id=%s FOR UPDATE", meal_id)
    if not m or m["status"] not in ("confirmed", "ready", "picked_up"):
        raise AppError("NOT_OPEN", "Only a meal that is still on its way can be marked missing.")
    audit(t, actor, "mark_missing", f"meal:{meal_id}", reason)
    _, net = ledger.split(t, m["cook_price_paise"])
    rider = scalar(t, "SELECT rider_id FROM routes WHERE id=%s", m["route_id"]) if m["route_id"] else None
    by_rider = net if m["status"] == "picked_up" and rider else 0
    by_us = net - by_rider if m["status"] in ("ready", "picked_up") else 0
    n = scalar(t, "SELECT count(*) FROM journal WHERE ref LIKE %s", f"meal:{meal_id}:missing%")
    ref = f"meal:{meal_id}:missing" + (f":{n}" if n else "")
    posted = ledger.post(t, ref, "missing", [("rider_recoverable", rider, by_rider), ("goodwill", None, by_us), ("cook_payable", m["cook_id"], -(by_rider + by_us))])
    t.execute("""INSERT INTO incidents (meal_id,kind,credit_paise,cook_share_paise,rider_share_paise,dabba_share_paise,journal_ref,explanation,at)
        VALUES (%s,'missing',0,0,%s,%s,%s,%s,%s)""", (meal_id, by_rider, by_us, ref if posted else None, "The meal never arrived, so it was not charged.", clock.now()))
    t.execute("UPDATE meals SET status='missing' WHERE id=%s", (meal_id,))
    notify(t, scalar(t, "SELECT payer_id FROM households WHERE id=%s", m["household_id"]), f"missing:{meal_id}", "Your lunch did not arrive. You have not been charged.")


def dispute(t, user_id, cook_id, incident_id, reason):
    i = one(t, "SELECT i.*, m.cook_id FROM incidents i JOIN meals m ON m.id=i.meal_id WHERE i.id=%s", incident_id)
    if not i or i["cook_id"] != cook_id or not i["cook_share_paise"]:
        raise not_found("charge")
    if clock.now() - i["at"] > timedelta(hours=setting(t, "dispute_hours")):
        raise AppError("TOO_LATE", f"Charges can be disputed for {setting(t, 'dispute_hours')} hours.")
    if not (reason or "").strip():
        raise AppError("REASON_REQUIRED", "Tell us what happened.", 422)
    d = scalar(t, "INSERT INTO disputes (incident_id,raised_by,reason,at) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id", incident_id, user_id, reason, clock.now())
    if not d:
        raise AppError("ALREADY_DISPUTED", "You have already disputed this charge.")
    alert(t, "dispute", f"dispute:{d}", "A cook disputes a charge", dispute_id=d)
    return {"dispute_id": d}


def decide(t, actor, dispute_id, uphold, reason):
    d = one(t, """SELECT d.*, i.cook_share_paise, m.cook_id, m.id AS meal_id FROM disputes d JOIN incidents i ON i.id=d.incident_id
        JOIN meals m ON m.id=i.meal_id WHERE d.id=%s FOR UPDATE OF d""", dispute_id)
    if not d or d["status"] != "open":
        raise AppError("NOT_OPEN", "That dispute is already settled.")
    audit(t, actor, "uphold_dispute" if uphold else "reject_dispute", f"dispute:{dispute_id}", reason, d["cook_share_paise"])
    if uphold:
        ledger.post(t, f"dispute:{dispute_id}", "dispute_upheld", [("goodwill", None, d["cook_share_paise"]), ("cook_payable", d["cook_id"], -d["cook_share_paise"])])
    t.execute("UPDATE disputes SET status=%s WHERE id=%s", ("upheld" if uphold else "rejected", dispute_id))
    t.execute("UPDATE alerts SET status='resolved' WHERE dedupe=%s", (f"dispute:{dispute_id}",))
    notify(t, d["raised_by"], f"dispute:{dispute_id}", f"We {'agreed with you and returned ' + rupees(d['cook_share_paise']) if uphold else 'kept the charge: ' + reason}.")
