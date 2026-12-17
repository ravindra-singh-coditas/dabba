"""Sign-in, households, diets and addresses."""
import hashlib, re, secrets
from datetime import timedelta

from .core import DEV, AppError, clock, decrypt, encrypt, keyed_hash, km, not_found, one, rows, scalar, setting

ALLERGENS = ("peanut", "tree_nut", "milk", "gluten", "soy", "egg", "fish", "shellfish", "sesame", "mustard")


def clean_phone(p):
    d = re.sub(r"\D", "", p or "")[-10:]
    if not re.fullmatch(r"[6-9]\d{9}", d):
        raise AppError("BAD_PHONE", "Enter a 10-digit Indian mobile number.", 422)
    return d


def request_otp(t, phone):
    if not DEV:
        raise AppError("SMS_NOT_CONFIGURED", "Sign-in codes need an SMS provider, which is not set up yet.", 503)
    h, now = keyed_hash(clean_phone(phone)), clock.now()
    last = one(t, "SELECT sent_at FROM otps WHERE phone_hash=%s", h)
    if last and timedelta(0) <= now - last["sent_at"] < timedelta(seconds=30):
        raise AppError("TOO_SOON", "Wait 30 seconds before asking for another code.", 429)
    code = f"{secrets.randbelow(10**6):06d}"
    t.execute("""INSERT INTO otps VALUES (%s,%s,%s,0,%s) ON CONFLICT (phone_hash) DO UPDATE
                 SET code_hash=excluded.code_hash, expires_at=excluded.expires_at, attempts=0, sent_at=excluded.sent_at""",
              (h, keyed_hash(code), now + timedelta(minutes=5), now))
    return {"sent": True, "dev_code": code}


def verify_otp(t, phone, code, name=None, role="customer", referral=None):
    """Returns (response, error). The failed attempt must be saved, so errors are returned, not raised."""
    p = clean_phone(phone)
    h, now = keyed_hash(p), clock.now()
    o = one(t, "SELECT * FROM otps WHERE phone_hash=%s FOR UPDATE", h)
    if not o or o["expires_at"] < now or o["attempts"] >= 5:
        return None, AppError("CODE_EXPIRED", "That code has expired. Ask for a new one.", 401)
    if not secrets.compare_digest(o["code_hash"], keyed_hash(str(code))):
        t.execute("UPDATE otps SET attempts=attempts+1 WHERE phone_hash=%s", (h,))
        return None, AppError("WRONG_CODE", "That code is not right. Check it and try again.", 401)
    u = one(t, "SELECT * FROM users WHERE phone_hash=%s", h)
    if not u:
        if role not in ("customer", "cook"):
            return None, AppError("NOT_INVITED", "Ask Dabba operations to add you first.", 403)
        if not (name or "").strip():
            return None, AppError("NAME_NEEDED", "Enter your name to create an account.", 422)
        u = create_user(t, role, name, p, referral)
    t.execute("DELETE FROM otps WHERE phone_hash=%s", (h,))
    return {"token": open_session(t, u["id"]), "role": u["role"], "name": u["name"]}, None


def create_user(t, role, name, phone, referral=None):
    p = clean_phone(phone)
    ref = None
    if referral:
        ref = scalar(t, "SELECT id FROM users WHERE referral_code=%s AND role='customer'", referral.strip().upper())
        if not ref:
            raise AppError("BAD_REFERRAL", "That referral code does not exist.", 422)
    u = one(t, """INSERT INTO users (role,name,phone_hash,phone_enc,referral_code,referred_by,created_at)
                  VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (phone_hash) DO NOTHING RETURNING *""",
            role, name.strip(), keyed_hash(p), encrypt(p),
            secrets.token_hex(4).upper() if role == "customer" else None, ref, clock.now())
    if not u:
        raise AppError("PHONE_USED", "That phone number already has an account.")
    if role == "customer":
        hid = scalar(t, "INSERT INTO households (payer_id) VALUES (%s) RETURNING id", u["id"])
        u["household_id"] = hid
    return u


def open_session(t, user_id):
    token = secrets.token_urlsafe(32)
    t.execute("INSERT INTO sessions VALUES (%s,%s,%s)", (token_hash(token), user_id, clock.now() + timedelta(days=30)))
    return token


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def user_for(t, token):
    return one(t, """SELECT u.*, h.id AS household_id, c.id AS cook_id FROM sessions s JOIN users u ON u.id=s.user_id
        LEFT JOIN households h ON h.payer_id=u.id LEFT JOIN cooks c ON c.user_id=u.id
        WHERE s.token_hash=%s AND s.expires_at>%s""", token_hash(token), clock.now())


# ---- households
def lock_household(t, hid):
    t.execute("SELECT id FROM households WHERE id=%s FOR UPDATE", (hid,))


def check_diet(diet):
    """Allergies must be answered: an empty list means "none", a missing one is refused."""
    if not isinstance(diet, dict) or not isinstance(diet.get("allergies"), list) or not isinstance(diet.get("jain"), bool):
        raise AppError("DIET_NEEDED", "Say which allergies this person has, or choose none.", 422)
    bad = set(diet["allergies"]) - set(ALLERGENS)
    if bad:
        raise AppError("UNKNOWN_ALLERGEN", f"Unknown allergen: {', '.join(sorted(map(str, bad)))}.", 422)
    return {"allergies": sorted(set(diet["allergies"])), "jain": diet["jain"]}


def add_member(t, hid, name, diet):
    if not (name or "").strip():
        raise AppError("NAME_NEEDED", "Enter this person's name.", 422)
    return scalar(t, "INSERT INTO members (household_id,name,diet_enc) VALUES (%s,%s,%s) RETURNING id",
                  hid, name.strip(), encrypt(check_diet(diet)))


def members(t, hid, ids=None):
    ms = rows(t, "SELECT id,name,diet_enc FROM members WHERE household_id=%s ORDER BY id", hid)
    if ids is not None:
        ms = [m for m in ms if m["id"] in set(ids)]
        if len(ms) != len(set(ids)) or not ms:
            raise not_found("person")
    return [{"id": m["id"], "name": m["name"], "diet": decrypt(m["diet_enc"])} for m in ms]


def set_diet(t, hid, member_id, diet):
    from . import orders
    lock_household(t, hid)
    members(t, hid, [member_id])
    t.execute("UPDATE members SET diet_enc=%s WHERE id=%s", (encrypt(check_diet(diet)), member_id))
    return orders.recheck(t, member_id=member_id)


def add_address(t, hid, label, text, lat, lon):
    if not (text or "").strip() or not (label or "").strip():
        raise AppError("ADDRESS_NEEDED", "Enter a label and the full address.", 422)
    ok = any(km(lat, lon, a["lat"], a["lon"]) <= a["radius_km"] for a in setting(t, "service_areas"))
    norm = re.sub(r"[^a-z0-9]", "", text.lower())
    aid = scalar(t, """INSERT INTO addresses (household_id,label,text_enc,text_hash,lat,lon,deliverable)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""", hid, label.strip(), encrypt(text.strip()), keyed_hash(norm), lat, lon, ok)
    return {"id": aid, "deliverable": ok}


def address(t, hid, address_id, must_deliver=True):
    a = one(t, "SELECT * FROM addresses WHERE id=%s AND household_id=%s", address_id, hid)
    if not a:
        raise not_found("address")
    if must_deliver and not a["deliverable"]:
        raise AppError("OUTSIDE_AREA", "We do not deliver to that address yet.", 422)
    return a
