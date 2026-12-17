# Dabba

Home-cooked lunch by monthly subscription. Customers subscribe, home cooks set their own menu, price and limit, riders deliver and bring the steel boxes back, and a small team keeps the day on track.

The rates, times and limits are working assumptions until the client answers the questions in [requirement.md](requirement.md). Operations can change them in the app.

## Run it

You need [Podman](https://podman.io).

```sh
./scripts/up.sh
```

Open http://127.0.0.1:8000 and sign in with one of these example numbers. The code is filled in for you in test mode.

| Role | Number |
|---|---|
| Customer | 9800000030 |
| Cook | 9800000020 |
| Rider | 9800000010 |
| Operations | 9800000001 |
| Finance | 9800000002 |

## Test it

You also need [uv](https://docs.astral.sh/uv/) and Google Chrome.

```sh
./scripts/db.sh            # start the database
./scripts/test.sh          # everything except load, in parallel
./scripts/test.sh load     # 50 cooks and 6,000 meals, about a minute
python3 scripts/check_traceability.py
```

## Where things are

| Path | What it holds |
|---|---|
| `requirement.md`, `spec.md`, `design.html` | What to build, the exact rules, and the structure |
| `plans/`, `tasks.md`, `test-cases.md` | Module plans, progress and tests |
| `backend/dabba/` | Business rules, API and scheduled jobs |
| `backend/dabba/web/` | The customer, cook, rider, operations and finance apps |
| `backend/tests/` | One automated test for every ID in `test-cases.md` |

The apps are web apps that can be added to a phone's home screen. The rider app opens and records drops with no signal.

## Before real customers use it

- **SMS:** sign-in codes are only shown on screen in test mode. Outside it, sign-in is refused until a provider is connected.
- **Payments, refunds and payouts:** recorded in the books, but no real money moves until a provider is chosen (Q21).
- **Messages:** shown inside the app only. There is no push, SMS or masked calling yet.
- **Service area:** set to an example area in Pune. Replace `service_areas` with the real cities (Q17).
- **Pilot data:** there is no import yet (Q20).
- **Tax and data retention:** not covered until Dabba's advisers reply (Q16).

Outside test mode, set `DABBA_DATABASE_URL`, `DABBA_SECRET` (encrypts personal data; losing it makes that data unreadable) and `DABBA_WEBHOOK_SECRET`, and serve over HTTPS. Add the first operations user with `python -m dabba.admin "Name" 98XXXXXXXX`.
