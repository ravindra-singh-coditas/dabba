"""Clock, settings, database, errors and encryption: everything the modules share."""
import base64, hashlib, hmac, json, math, os, threading, time as _time
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from cryptography.fernet import Fernet
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

IST = ZoneInfo("Asia/Kolkata")
DEV = os.environ.get("DABBA_ENV", "production") == "dev"


# ---- errors
class AppError(Exception):
    def __init__(self, code, message, http=409, **extra):
        super().__init__(code)
        self.code, self.message, self.http, self.extra = code, message, http, extra


def not_found(what):
    return AppError("NOT_FOUND", f"That {what} does not exist.", 404)


# ---- clock. Only the server decides what time it is.
class Clock:
    offset = timedelta(0)

    def now(self):
        return datetime.now(IST) + self.offset

    def set(self, when):
        self.offset = when - datetime.now(IST)

    def today(self):
        return self.now().date()


clock = Clock()


def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, time(h, m), IST)


# ---- settings: working assumptions, changeable without a release
DEFAULTS = {
    "cutoff": "20:00",                  # Q1, the evening before
    "late_skips_per_month": 2,          # Q2
    "late_skip_deadline": "08:00",      # Q2
    "commission_bp": 1500,              # Q6, placeholder: 15%
    "late_credit_bp": 2500,             # Q7
    "late_full_credit_minutes": 45,     # Q7
    "dispute_hours": 48,                # Q8
    "referral_enabled": False,          # Q10
    "referral_credit_paise": 10000,     # Q10
    "referral_after_meals": 5,          # Q10
    "box_reminder_at": 3,               # Q11
    "box_alert_at": 5,                  # Q11
    "pickup_by": "11:45",               # Q13
    "deliver_by": "13:00",              # Q13
    "confirm_by": "08:30",
    "backup_until": "10:00",
    "new_cook_places": 2,               # Q15, in every 10 results
    "new_cook_ratings": 20,             # Q15
    "hold_minutes": 10,
    "radius_km": 5.0,
    "rider_kmph": 18,
    "stop_minutes": 4,
    # Cities are unknown (Q17). This example area must be replaced before launch.
    "service_areas": [{"name": "Example area", "lat": 18.5204, "lon": 73.8567, "radius_km": 15}],
}


def setting(tx, key):
    row = tx.execute("SELECT value FROM settings WHERE key=%s", (key,)).fetchone()
    return row["value"] if row else DEFAULTS[key]


# ---- database
_pool = None


def init_db(url=None):
    global _pool
    url = url or os.environ.get("DABBA_DATABASE_URL", "postgresql://dabba:dabba@127.0.0.1:5544/dabba")
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("SELECT pg_advisory_lock(20261217)")
        c.execute(Path(__file__).with_name("schema.sql").read_text())
    if _pool:
        _pool.close()
    _pool = ConnectionPool(url, min_size=2, max_size=20, kwargs={"row_factory": dict_row}, open=True)


@contextmanager
def tx():
    with _pool.connection() as conn, conn.transaction():
        yield conn


def run(fn, *args, **kw):
    """Run fn(tx, ...) in one transaction, retrying if the database had to break a deadlock."""
    for attempt in range(6):
        try:
            with tx() as t:
                return fn(t, *args, **kw)
        except (psycopg.errors.DeadlockDetected, psycopg.errors.SerializationFailure):
            if attempt == 5:
                raise
            _time.sleep(0.02 * 2 ** attempt)


def one(t, sql, *args):
    return t.execute(sql, args).fetchone()


def rows(t, sql, *args):
    return t.execute(sql, args).fetchall()


def scalar(t, sql, *args):
    r = t.execute(sql, args).fetchone()
    return next(iter(r.values())) if r else None


# ---- encryption for phone numbers, addresses and diets
def _key():
    k = os.environ.get("DABBA_SECRET")
    if not k:
        if not DEV:
            raise RuntimeError("DABBA_SECRET must be set outside development")
        k = "development-only-secret"
    return hashlib.sha256(k.encode()).digest()


def encrypt(value):
    return Fernet(base64.urlsafe_b64encode(_key())).encrypt(json.dumps(value).encode()).decode()


def decrypt(token):
    return json.loads(Fernet(base64.urlsafe_b64encode(_key())).decrypt(token.encode()))


def keyed_hash(value):
    return hmac.new(_key(), value.encode(), hashlib.sha256).hexdigest()


# ---- small helpers
def km(lat1, lon1, lat2, lon2):
    p = math.radians
    a = math.sin(p(lat2 - lat1) / 2) ** 2 + math.cos(p(lat1)) * math.cos(p(lat2)) * math.sin(p(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def alert(t, kind, dedupe, title, *, day=None, act_by=None, meals=0, **details):
    """One cause, one alert: the same dedupe key updates the existing alert."""
    t.execute(
        """INSERT INTO alerts (kind,dedupe,title,date,act_by,meals,details,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (dedupe) DO UPDATE SET title=excluded.title, meals=excluded.meals, details=excluded.details""",
        (kind, dedupe, title, day or clock.today(), act_by, meals, Jsonb(details), clock.now()))


def notify(t, user_id, dedupe, text):
    t.execute("INSERT INTO notifications (dedupe,user_id,text,created_at) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
              (dedupe, user_id, text, clock.now()))


def audit(t, actor, action, target, reason, amount=None):
    if not (reason or "").strip():
        raise AppError("REASON_REQUIRED", "Say why you are doing this.", 422)
    t.execute("INSERT INTO audit_log (actor_id,action,target,reason,amount_paise,at) VALUES (%s,%s,%s,%s,%s,%s)",
              (actor, action, target, reason.strip(), amount, clock.now()))


def rupees(paise):
    return f"Rs {paise // 100:,}" + (f".{paise % 100:02d}" if paise % 100 else "")
