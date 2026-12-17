import json, os, uuid
from datetime import date, datetime, timedelta

os.environ["DABBA_ENV"] = "dev"
import psycopg
import pytest

from dabba import accounts, cooks, core, delivery, fairness, growth, jobs, ledger, money, ops, orders, subs
from dabba.core import IST, at, clock, one, rows, run, scalar

ADMIN = os.environ.get("DABBA_TEST_ADMIN", "postgresql://dabba:dabba@127.0.0.1:5544/dabba")
DB = os.environ.get("DABBA_TEST_DB", "dabba_test")
PEANUT = {"allergies": ["peanut"], "jain": False}
JAIN = {"allergies": [], "jain": True}
ANY = {"allergies": [], "jain": False}
JUN1 = date(2027, 6, 1)  # a Tuesday; June has 22 working days from here
D = lambda n: date(2027, 6, n)


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{DB}"')
    core.init_db(ADMIN.rsplit("/", 1)[0] + "/" + DB)
    yield
    core._pool.close()


@pytest.fixture(autouse=True)
def clean(database):
    with core.tx() as t:
        names = ",".join(r["tablename"] for r in rows(t, "SELECT tablename FROM pg_tables WHERE schemaname='public'"))
        t.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    yield
    clock.offset = timedelta(0)


def q(sql, *a):
    return run(lambda t: rows(t, sql, *a))


def val(sql, *a):
    return run(lambda t: scalar(t, sql, *a))


def refused(code, fn, *a, **k):
    with pytest.raises(core.AppError) as e:
        run(fn, *a, **k)
    assert e.value.code == code, (e.value.code, e.value.message)
    return e.value


class World:
    """Builds a small Dabba: cooks at km offsets, customers, riders, and whole days of service."""
    def __init__(self):
        self.n = 0
        self.time(date(2027, 5, 31), "10:00")
        self.ops = self.staff("ops")
        self.fin = self.staff("finance")

    def time(self, day, hhmm, sec=0):
        clock.set(at(day, hhmm) + timedelta(seconds=sec))

    def phone(self):
        self.n += 1
        return f"98{self.n:08d}"

    def staff(self, role):
        return run(accounts.create_user, role, f"{role.title()} Person", self.phone())["id"]

    def cook(self, name="Sunita", limit=40, standby=0, price=12000, km=0.5, dishes=None, menu=True, approve=True):
        def go(t):
            u = accounts.create_user(t, "cook", name, self.phone())
            c = cooks.register(t, u["id"], f"{name}'s kitchen", 18.5204 + km / 111.2, 73.8567, "LIC1", date(2030, 1, 1))
            cooks.set_price(t, c, price)
            cooks.set_defaults(t, c, limit, standby)
            if approve:
                ops.review_cook(t, self.ops, c, True, "Visited")
            return c
        c = run(go)
        if menu:
            self.menu(c, dishes)
        return c

    def menu(self, c, dishes=None, weeks=None):
        """dishes: {date: [(name, allergens, jain)]} or a list used every weekday."""
        dishes = dishes if dishes is not None else [("Rajma chawal", [], True)]
        for w in weeks or [date(2027, 5, 31) + timedelta(days=7 * i) for i in range(5)]:
            days = [w + timedelta(days=i) for i in range(5)]
            ds = [dict(date=d, name=n, allergens=al, jain=j) for d in days for n, al, j in (dishes.get(d, []) if isinstance(dishes, dict) else dishes)]
            if ds:
                run(cooks.publish_menu, c, w, ds)

    def customer(self, *diets, name="Asha", referral=None, text=None, km=0.0, phone=None):
        diets = diets or (ANY,)
        def go(t):
            u = accounts.create_user(t, "customer", name, phone or self.phone(), referral)
            u["members"] = [accounts.add_member(t, u["household_id"], f"{name} {i}", d) for i, d in enumerate(diets)]
            u["address"] = accounts.add_address(t, u["household_id"], "Office", text or f"{self.n} Example Road", 18.5204 - km / 111.2, 73.8567)["id"]
            return u
        return run(go)

    def pay(self, ref, ok=True, method=None, times=1):
        amt = val("SELECT amount_paise FROM payments WHERE provider_ref=%s", ref)
        body = json.dumps({"type": "payment.captured" if ok else "payment.failed", "provider_ref": ref, "amount_paise": amt, "method": method or f"{ref}@upi"}).encode()
        return [run(money.webhook, body, money.sign(body)) for _ in range(times)][-1]

    def subscribe(self, u, cook, start=JUN1, method=None, **k):
        s = run(subs.subscribe, u["household_id"], cook, u["address"], start, **k)
        if s["payment"]:
            self.pay(s["payment"]["provider_ref"], method=method)
        return s["subscription_id"]

    def nightly(self, day):
        self.time(day - timedelta(days=1), "20:05")
        return jobs.run_daily("create_orders", day - timedelta(days=1))

    def route(self, day, *cook_ids, rider=None):
        rider = rider or self.staff("rider")
        r = run(delivery.create_route, rider, day, None, list(cook_ids))
        return rider, r["route_id"]

    def event(self, rider, type, day=None, hhmm=None, eid=None, **k):
        when = (at(day, hhmm) if day else clock.now()).isoformat()
        return dict(event_id=eid or str(uuid.uuid4()), type=type, device_time=when, **k)

    def send(self, rider, *evs):
        return [run(delivery.process, rider, e) for e in evs]

    def stops(self, route, kind):
        return q("SELECT * FROM stops WHERE route_id=%s AND kind=%s ORDER BY seq", route, kind)

    def serve(self, day, *cook_ids, ready="11:20", arrive="11:25", pick="11:30", drop="12:30"):
        """A whole lunch: orders, cooking, pickup and drops."""
        self.nightly(day)
        self.time(day, ready)
        for c in cook_ids:
            run(cooks.mark_ready, c, day)
        rider, r = self.route(day, *cook_ids)
        for s in self.stops(r, "pickup"):
            self.time(day, arrive)
            self.send(rider, self.event(rider, "arrived", stop_id=s["id"]))
            self.time(day, pick)
            self.send(rider, self.event(rider, "picked_up", stop_id=s["id"]))
        self.time(day, drop)
        for s in self.stops(r, "drop"):
            res = self.send(rider, self.event(rider, "dropped", stop_id=s["id"]))
            assert res[0]["status"] == "received", res
        return rider, r

    def bal(self, account, party):
        return run(ledger.credit_balance, account, party)

    def meals(self, **w):
        return q("SELECT * FROM meals WHERE " + " AND ".join(f"{k}=%s" for k in w) + " ORDER BY date,id", *w.values())

    def day(self, cook, day):
        return q("SELECT * FROM cook_days WHERE cook_id=%s AND date=%s", cook, day)[0]


@pytest.fixture
def w():
    return World()


@pytest.fixture
def api():
    from fastapi.testclient import TestClient
    from dabba.api import app
    import dabba.api as m
    m.init_db = lambda: None  # the test database is already open
    with TestClient(app, raise_server_exceptions=False) as c:
        def call(method, path, user, body=None, key=None, **params):
            tok = run(accounts.open_session, user["id"] if isinstance(user, dict) else user)
            h = {"Authorization": f"Bearer {tok}", "Idempotency-Key": key or str(uuid.uuid4())}
            return c.request(method, path, headers=h, json=body, params=params)
        call.client = c
        yield call
