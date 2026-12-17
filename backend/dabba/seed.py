"""python -m dabba.seed: example people for trying the apps. Development only."""
from datetime import date, timedelta

from . import accounts, cooks, ops, subs
from .core import DEV, clock, init_db, run, scalar

LAT, LON = 18.5204, 73.8567
DISHES = [[("Rajma chawal, jeera aloo", [], False), ("Moong dal, lauki (Jain)", [], True)], [("Chole, roti", ["gluten"], False), ("Kadhi rice (Jain)", ["milk"], True)],
          [("Sambar rice, poriyal", ["mustard"], False), ("Dal khichdi (Jain)", [], True)], [("Palak paneer, roti", ["milk", "gluten"], False), ("Tur dal, bhindi (Jain)", [], True)], [("Veg pulao, raita", ["milk"], False), ("Sabudana khichdi (Jain)", ["peanut"], True)]]


def go(t):
    if scalar(t, "SELECT count(*) FROM users"):
        return print("There is already data here, so nothing was added.")
    admin = accounts.create_user(t, "ops", "Ops Person", "9800000001")["id"]
    accounts.create_user(t, "finance", "Finance Person", "9800000002")
    for i in range(3):
        accounts.create_user(t, "rider", f"Rider {i + 1}", f"980000001{i}")
    monday = clock.today() - timedelta(days=clock.today().weekday())
    for i, n in enumerate(["Sunita", "Meena", "Farah", "Gomti", "Lakshmi", "Harish"]):
        u = accounts.create_user(t, "cook", n, f"980000002{i}")
        c = cooks.register(t, u["id"], f"{n}'s kitchen", LAT + 0.006 * (i - 2), LON + 0.004 * (i % 3), f"EXAMPLE-{i}", date(2099, 1, 1))
        cooks.set_price(t, c, 11000 + 500 * i)
        cooks.set_defaults(t, c, 40, 8)
        ops.review_cook(t, admin, c, True, "Example data")
        for w in range(6):
            wk = monday + timedelta(days=7 * w)
            cooks.publish_menu(t, c, wk, [dict(date=wk + timedelta(days=d), name=a, allergens=b, jain=j) for d in range(5) for a, b, j in DISHES[(d + i) % 5]])
    cu = accounts.create_user(t, "customer", "Asha", "9800000030")
    for n, d in (("Asha", {"allergies": [], "jain": False}), ("Nikhil", {"allergies": ["peanut"], "jain": False}), ("Pooja", {"allergies": [], "jain": True})):
        accounts.add_member(t, cu["household_id"], n, d)
    accounts.add_address(t, cu["household_id"], "Office", "4th floor, Example Tower", LAT, LON)
    accounts.add_address(t, cu["household_id"], "Home", "12 Example Lane", LAT + .01, LON + .01)
    print("Added. Sign in with: customer 9800000030, cook 9800000020, rider 9800000010, ops 9800000001, finance 9800000002")


if __name__ == "__main__":
    if not DEV:
        raise SystemExit("Example data is for development only. Set DABBA_ENV=dev.")
    init_db()
    run(go)
