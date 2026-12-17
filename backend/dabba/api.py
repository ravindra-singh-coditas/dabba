"""HTTP API. Every route names the roles that may call it; nothing is open by accident."""
import hashlib, json, logging, time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

import psycopg
from fastapi import Body, FastAPI, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb

from . import accounts, cooks, delivery, fairness, growth, jobs, ledger, money, ops, orders, subs
from .core import DEV, AppError, clock, decrypt, init_db, not_found, one, rows, run, scalar, setting

log = logging.getLogger("dabba.access")
WEB = Path(__file__).with_name("web")


@asynccontextmanager
async def lifespan(_):
    init_db()
    yield


app = FastAPI(title="Dabba", lifespan=lifespan, docs_url="/docs" if DEV else None, redoc_url=None, openapi_url="/openapi.json" if DEV else None)
C, K, R, O, F = "customer", "cook", "rider", "ops", "finance"


@app.middleware("http")
async def access_log(request: Request, call_next):
    """Route template only: no query strings, names, numbers or addresses."""
    t0 = time.perf_counter()
    res = await call_next(request)
    r = request.scope.get("route")
    log.info("%s %s %s %dms", request.method, getattr(r, "path", "-"), res.status_code, (time.perf_counter() - t0) * 1000)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "no-referrer"
    res.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'" if not request.url.path.startswith("/docs") else "default-src * 'unsafe-inline'"
    return res


def problem(code, message, http, **extra):
    return JSONResponse(jsonable_encoder({"error": code, "message": message, **extra}), http)


@app.exception_handler(AppError)
async def app_error(_, e):
    return problem(e.code, e.message, e.http, **e.extra)


@app.exception_handler(RequestValidationError)
async def bad_request(_, e):
    return problem("BAD_REQUEST", "Something in that request is missing or has the wrong format.", 422)


@app.exception_handler(Exception)
async def crash(_, e):
    log.error("unhandled %s", type(e).__name__)
    return problem("SERVER_ERROR", "Something went wrong on our side. Nothing was changed. Try again.", 500)


def route(method, path, *roles):
    """Register fn(t, user, args) behind a role check, in one transaction, safe to retry."""
    assert roles, path

    def wrap(fn):
        def endpoint(request: Request, body: dict = Body(default={}), authorization: str = Header(""), idempotency_key: str = Header("")):
            args = {**request.query_params, **body, **request.path_params}

            def go(t):
                u = accounts.user_for(t, authorization.removeprefix("Bearer "))
                if not u:
                    raise AppError("SIGN_IN", "Please sign in again.", 401)
                if u["role"] not in roles:
                    raise AppError("FORBIDDEN", "Your account can't do that.", 403)
                if method == "GET":
                    return fn(t, u, Args(args))
                if not idempotency_key:
                    raise AppError("KEY_NEEDED", "Send an Idempotency-Key header.", 400)
                fp = hashlib.sha256(json.dumps([request.url.path, args], sort_keys=True, default=str).encode()).hexdigest()
                if not one(t, "INSERT INTO idempotency (user_id,key,fingerprint) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING key", u["id"], idempotency_key, fp):
                    old = one(t, "SELECT * FROM idempotency WHERE user_id=%s AND key=%s", u["id"], idempotency_key)
                    if old["fingerprint"] != fp:
                        raise AppError("KEY_REUSED", "That Idempotency-Key was used for a different request.", 422)
                    return old["response"]
                res = jsonable_encoder(fn(t, u, Args(args)) or {"status": "ok"})
                t.execute("UPDATE idempotency SET response=%s WHERE user_id=%s AND key=%s", (Jsonb(res), u["id"], idempotency_key))
                return res
            try:
                res = run(go)
            except psycopg.Error as e:
                if e.sqlstate == "DB001":
                    raise AppError("PERIOD_CLOSED", "That month is closed.")
                raise
            return res if isinstance(res, Response) else JSONResponse(jsonable_encoder(res))
        endpoint.roles = roles
        app.add_api_route(path, endpoint, methods=[method], name=fn.__name__)
        return fn
    return wrap


def _whole(v):
    if isinstance(v, (bool, float)):
        raise ValueError
    return int(v)


class Args(dict):
    """Turn missing or malformed input into a clear 422."""
    def _get(self, k, conv, default):
        v = self.get(k)
        if v is None or v == "":
            if default is ...:
                raise AppError("BAD_REQUEST", f"{k} is needed.", 422)
            return default
        try:
            return conv(v)
        except (ValueError, TypeError, AttributeError):
            raise AppError("BAD_REQUEST", f"{k} has the wrong format.", 422)

    def int(self, k, d=...): return self._get(k, _whole, d)
    def float(self, k, d=...): return self._get(k, float, d)
    def str(self, k, d=...): return self._get(k, str, d)
    def date(self, k, d=...): return self._get(k, date.fromisoformat, d)
    def bool(self, k): return self.get(k) is True
    def ids(self, k): return self._get(k, lambda v: [int(x) for x in (v if isinstance(v, list) else str(v).split(","))], None)


# ---- open routes
def public(fn):
    fn.roles = ("public",)
    return fn


@app.post("/auth/otp")
@public
def auth_otp(body: dict = Body()):
    return run(accounts.request_otp, str(body.get("phone", "")))


@app.post("/auth/verify")
@public
def auth_verify(body: dict = Body()):
    res, err = run(accounts.verify_otp, str(body.get("phone", "")), body.get("code"), body.get("name"), body.get("role", "customer"), body.get("referral"))
    if err:
        raise err
    return res


@app.post("/webhooks/payments")
@public
async def payments_webhook(request: Request, x_signature: str = Header("")):
    from starlette.concurrency import run_in_threadpool
    body = await request.body()
    return await run_in_threadpool(run, money.webhook, body, x_signature)


@app.get("/health")
@public
def health():
    return {"ok": run(lambda t: scalar(t, "SELECT 1")) == 1}


# ---- everyone signed in
@route("GET", "/me", C, K, R, O, F)
def me(t, u, a):
    return {"name": u["name"], "role": u["role"], "now": clock.now(),
            "notices": rows(t, "SELECT id,text,created_at FROM notifications WHERE user_id=%s ORDER BY id DESC LIMIT 20", u["id"])}


# ---- customer
@route("GET", "/household", C)
def household(t, u, a):
    h = u["household_id"]
    ads = rows(t, "SELECT id,label,text_enc,deliverable FROM addresses WHERE household_id=%s ORDER BY id", h)
    return {"members": accounts.members(t, h), "addresses": [{"id": x["id"], "label": x["label"], "text": decrypt(x["text_enc"]), "deliverable": x["deliverable"]} for x in ads],
            "allergens": accounts.ALLERGENS, "credit_paise": subs.available_credit(t, h), "boxes": [b["code"] for b in delivery.outstanding(t, h)],
            "referral_code": u["referral_code"] if setting(t, "referral_enabled") else None}


@route("POST", "/household/members", C)
def member_add(t, u, a):
    return {"id": accounts.add_member(t, u["household_id"], a.str("name"), a.get("diet"))}


@route("PUT", "/household/members/{id}/diet", C)
def member_diet(t, u, a):
    return accounts.set_diet(t, u["household_id"], a.int("id"), a.get("diet"))


@route("POST", "/household/addresses", C)
def address_add(t, u, a):
    return accounts.add_address(t, u["household_id"], a.str("label"), a.str("text"), a.float("lat"), a.float("lon"))


@route("GET", "/cooks", C)
def cooks_search(t, u, a):
    return growth.search(t, u["household_id"], a.int("address_id"), a.ids("member_ids"), a.date("start", None))


@route("GET", "/subscriptions/quote", C)
def sub_quote(t, u, a):
    q = subs.quote(t, u["household_id"], a.int("cook_id"), a.int("address_id"), a.date("start"), a.ids("member_ids"))
    return {k: v for k, v in q.items() if not k.startswith("_")}


@route("POST", "/subscriptions", C)
def sub_create(t, u, a):
    return subs.subscribe(t, u["household_id"], a.int("cook_id"), a.int("address_id"), a.date("start"), a.ids("member_ids"), a.bool("exclude_conflicts"))


@route("GET", "/subscriptions", C)
def sub_list(t, u, a):
    h = u["household_id"]
    ms = rows(t, """SELECT m.id,m.subscription_id,m.kind,m.date,m.status,m.price_paise,m.left_at,m.member_id,m.cook_id,mb.name AS member,mb.diet_enc,c.kitchen,d.name AS dish,ad.label AS address,
        r.meal_id IS NOT NULL AS rated, i.credit_paise AS credited_paise FROM meals m JOIN members mb ON mb.id=m.member_id JOIN cooks c ON c.id=m.cook_id LEFT JOIN dishes d ON d.id=m.dish_id
        JOIN addresses ad ON ad.id=m.address_id LEFT JOIN ratings r ON r.meal_id=m.id LEFT JOIN incidents i ON i.meal_id=m.id
        WHERE m.household_id=%s AND m.status NOT IN ('cancelled','held') AND m.date>=%s ORDER BY m.date,m.id""", h, clock.today() - timedelta(days=7))
    days = {m["date"] for m in ms}
    menu = cooks.dishes_for(t, {m["cook_id"] for m in ms}, days)
    for m in ms:
        diet = decrypt(m.pop("diet_enc"))
        if not m["dish"] and m["status"] == "planned":  # the dish this person will get, if the menu is out
            m["dish"] = (cooks.choose(menu.get((m["cook_id"], m["date"])), diet)[1] or {}).get("name")
    return {"subscriptions": rows(t, """SELECT s.id,s.status,s.start_date,s.end_date,s.price_paise,s.address_id,s.cook_id,s.member_ids,c.kitchen FROM subscriptions s JOIN cooks c ON c.id=s.cook_id
                WHERE household_id=%s AND s.status IN ('active','pending_payment') ORDER BY s.id""", h),
            "meals": ms, "free_until": {str(d): subs.before_cutoff(t, d) for d in days}, "late_skips_left": subs.late_skips_left(t, h, clock.today())}


@route("POST", "/subscriptions/{id}/changes", C)
def sub_change(t, u, a):
    h, s, kind = u["household_id"], a.int("id"), a.str("type")
    if kind == "skip":
        return subs.skip(t, h, s, a.date("date"), a.ids("member_ids"))
    if kind == "pause":
        return subs.pause(t, h, s, a.date("from"), a.date("to"))
    if kind == "redirect":
        return subs.redirect(t, h, s, a.date("date"), a.int("address_id"))
    raise AppError("BAD_REQUEST", "Choose skip, pause or redirect.", 422)


@route("POST", "/subscriptions/{id}/cancel", C)
def sub_cancel(t, u, a):
    return subs.cancel(t, u["household_id"], a.int("id"))


@route("POST", "/trials", C)
def trial(t, u, a):
    return growth.claim_trial(t, u, a.int("member_id"), a.int("cook_id"), a.int("address_id"), a.date("date"), a.str("method"))


@route("POST", "/meals/{id}/rating", C)
def meal_rate(t, u, a):
    growth.rate(t, u["household_id"], a.int("id"), a.get("food"), a.get("delivery"))


@route("POST", "/meals/{id}/incidents", C)
def meal_report(t, u, a):
    return fairness.report(t, u["household_id"], a.int("id"), a.str("kind"))


# ---- cook
def own_cook(u):
    if not u["cook_id"]:
        raise AppError("KITCHEN_NEEDED", "Add your kitchen first.", 409)
    return u["cook_id"]


@route("PUT", "/cooks/me", K)
def cook_register(t, u, a):
    return {"cook_id": cooks.register(t, u["id"], a.str("kitchen"), a.float("lat"), a.float("lon"), a.str("licence_no", None), a.date("licence_expiry", None))}


@route("GET", "/cooks/me", K)
def cook_me(t, u, a):
    cid = own_cook(u)
    c = cooks.get(t, cid, False)
    return {"kitchen": c["kitchen"], "status": c["status"], "default_limit": c["default_limit"], "default_standby": c["default_standby"],
            "price_paise": scalar(t, "SELECT price_paise FROM cook_prices WHERE cook_id=%s ORDER BY id DESC LIMIT 1", cid), "owed_paise": ledger.credit_balance(t, "cook_payable", cid),
            "allergens": accounts.ALLERGENS,
            "payouts": rows(t, "SELECT week_end,amount_paise FROM payouts WHERE cook_id=%s ORDER BY week_end DESC LIMIT 8", cid),
            "charges": rows(t, """SELECT i.id,m.date,i.cook_share_paise,i.explanation,d.status AS dispute FROM incidents i JOIN meals m ON m.id=i.meal_id
                LEFT JOIN disputes d ON d.incident_id=i.id WHERE m.cook_id=%s AND i.cook_share_paise>0 ORDER BY i.id DESC LIMIT 20""", cid)}


@route("PUT", "/cooks/me/price", K)
def cook_price(t, u, a):
    cooks.set_price(t, own_cook(u), a.int("price_paise"))


@route("PUT", "/cooks/me/limits", K)
def cook_limits(t, u, a):
    cooks.set_defaults(t, own_cook(u), a.int("limit"), a.int("standby"))


@route("GET", "/cooks/me/menus/{week}", K)
def menu_get(t, u, a):
    w = a.date("week")
    return {"dishes": rows(t, "SELECT date,name,allergens,jain FROM dishes WHERE cook_id=%s AND active AND date BETWEEN %s AND %s ORDER BY date,id", own_cook(u), w, w + timedelta(days=6))}


@route("PUT", "/cooks/me/menus/{week}", K)
def menu_put(t, u, a):
    ds = a.get("dishes") or []
    return cooks.publish_menu(t, own_cook(u), a.date("week"), [{**d, "date": Args(d).date("date"), "name": Args(d).str("name")} for d in ds])


@route("GET", "/cooks/me/days/{date}", K)
def day_get(t, u, a):
    return cooks.count_for(t, own_cook(u), a.date("date"))


@route("PUT", "/cooks/me/days/{date}", K)
def day_put(t, u, a):
    return orders.set_day(t, own_cook(u), a.date("date"), a.int("limit"), a.int("standby", None))


@route("POST", "/cooks/me/days/{date}/confirm", K)
def day_confirm(t, u, a):
    cooks.confirm_cooking(t, own_cook(u), a.date("date"))


@route("POST", "/cooks/me/days/{date}/cannot-cook", K)
def day_out(t, u, a):
    if a.date("date") < clock.today():
        raise AppError("TOO_LATE", "That day has passed.")
    return orders.cannot_cook(t, own_cook(u), a.date("date"))


@route("POST", "/cooks/me/days/{date}/ready", K)
def day_ready(t, u, a):
    if a.date("date") != clock.today():
        raise AppError("WRONG_DAY", "You can only mark today's food as ready.")
    return {"meals": cooks.mark_ready(t, own_cook(u), a.date("date"))}


@route("POST", "/incidents/{id}/dispute", K)
def incident_dispute(t, u, a):
    return fairness.dispute(t, u["id"], own_cook(u), a.int("id"), a.str("reason"))


# ---- rider
@route("GET", "/riders/me/route", R)
def rider_route(t, u, a):
    return delivery.route_for(t, u["id"], a.date("date", clock.today()))


@route("POST", "/delivery-events:batch", R)
def events(t, u, a):
    evs = a.get("events")
    if not isinstance(evs, list) or len(evs) > 200 or not all(isinstance(e, dict) for e in evs):
        raise AppError("BAD_REQUEST", "Send up to 200 events.", 422)
    return {"results": [delivery.process(t, u["id"], e) for e in evs], "server_time": clock.now()}


# ---- operations
@route("GET", "/ops/today", O)
def ops_today(t, u, a):
    d = a.date("date", clock.today())
    return ops.today(t, d) | {"unplaced": ops.unplaced(t, d)}


@route("POST", "/ops/alerts/{id}/resolve", O)
def ops_resolve(t, u, a):
    ops.resolve_alert(t, u["id"], a.int("id"), a.str("reason", ""))


@route("POST", "/ops/meals/{id}/reassign", O)
def ops_reassign(t, u, a):
    from .core import audit
    audit(t, u["id"], "reassign", f"meal:{a.int('id')}", a.str("reason", ""))
    orders.reassign(t, a.int("id"), a.int("cook_id"), a.str("reason"))


@route("POST", "/ops/meals/{id}/missing", O)
def ops_missing(t, u, a):
    fairness.mark_missing(t, u["id"], a.int("id"), a.str("reason", ""))


@route("POST", "/ops/cooks/{id}/cannot-cook", O)
def ops_cook_out(t, u, a):
    from .core import audit
    audit(t, u["id"], "cook_out", f"cook:{a.int('id')}", a.str("reason", ""))
    return orders.cannot_cook(t, a.int("id"), a.date("date"))


@route("POST", "/ops/credits", O)
def ops_credit(t, u, a):
    ops.credit(t, u["id"], a.int("household_id"), a.int("amount_paise"), a.str("reason", ""))


@route("POST", "/ops/cooks/{id}/review", O)
def ops_cook(t, u, a):
    ops.review_cook(t, u["id"], a.int("id"), a.bool("approve"), a.str("reason", ""))


@route("POST", "/ops/trials/{id}/review", O)
def ops_trial(t, u, a):
    growth.review_trial(t, u["id"], a.int("id"), a.bool("approve"), a.str("reason", ""))


@route("POST", "/ops/disputes/{id}/decide", O)
def ops_dispute(t, u, a):
    fairness.decide(t, u["id"], a.int("id"), a.bool("uphold"), a.str("reason", ""))


@route("GET", "/ops/disputes", O)
def ops_disputes(t, u, a):
    return {"disputes": rows(t, """SELECT d.id,d.reason,i.cook_share_paise,i.explanation,c.kitchen,m.date FROM disputes d JOIN incidents i ON i.id=d.incident_id
        JOIN meals m ON m.id=i.meal_id JOIN cooks c ON c.id=m.cook_id WHERE d.status='open' ORDER BY d.id""")}


@route("POST", "/ops/routes", O)
def ops_route(t, u, a):
    return delivery.create_route(t, a.int("rider_id"), a.date("date"), a.ids("meal_ids"), a.ids("cook_ids"))


@route("POST", "/ops/staff", O)
def ops_staff(t, u, a):
    from .core import audit
    role = a.str("role")
    if role not in (R, O, F):
        raise AppError("BAD_ROLE", "Choose rider, ops or finance.", 422)
    x = accounts.create_user(t, role, a.str("name"), a.str("phone"))
    audit(t, u["id"], "add_staff", f"user:{x['id']}", a.str("reason", f"New {role}"))
    return {"id": x["id"]}


@route("POST", "/ops/holidays", O)
def ops_holiday(t, u, a):
    return subs.add_holiday(t, a.date("date"), a.str("name"))


@route("GET", "/ops/settings", O, F)
def settings_get(t, u, a):
    return ops.settings(t)


@route("PUT", "/ops/settings/{key}", O)
def settings_put(t, u, a):
    ops.change_setting(t, u["id"], a.str("key"), a.get("value"), a.str("reason", ""))


# ---- finance
@route("GET", "/finance/periods/{month}", F)
def fin_get(t, u, a):
    m = date.fromisoformat(a.str("month") + "-01") if len(a.str("month")) == 7 else a.date("month")
    return money.summary(t, m) | {"exceptions": rows(t, "SELECT * FROM recon_exceptions WHERE status='open' ORDER BY id")}


@route("POST", "/finance/periods/{month}/close", F)
def fin_close(t, u, a):
    return money.close(t, u["id"], Args(m=a.str("month") + "-01").date("m"))


@route("GET", "/finance/periods/{month}/export", F)
def fin_export(t, u, a):
    return Response(money.export_csv(t, Args(m=a.str("month") + "-01").date("m")), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="dabba-{a.str("month")}.csv"'})


@route("POST", "/finance/settlements", F)
def fin_settle(t, u, a):
    ls = [{"provider_ref": Args(l).str("provider_ref"), "amount_paise": Args(l).int("amount_paise"), "fee_paise": Args(l).int("fee_paise", 0)} for l in a.get("lines") or []]
    return money.settle(t, ls)


@route("POST", "/finance/exceptions/{id}/resolve", F)
def fin_resolve(t, u, a):
    money.resolve_exception(t, u["id"], a.int("id"), a.str("reason", ""), a.int("household_id", None))


# ---- development only: a pretend payment provider and a movable clock
if DEV:
    @route("POST", "/dev/pay", C)
    def dev_pay(t, u, a):
        ref = a.str("provider_ref")
        p = one(t, "SELECT * FROM payments WHERE provider_ref=%s AND household_id=%s", ref, u["household_id"])
        if not p:
            raise not_found("payment")
        body = json.dumps({"type": "payment.captured" if a.get("ok", True) else "payment.failed", "provider_ref": ref, "amount_paise": p["amount_paise"], "method": a.str("method", f"test-{u['id']}@upi")}).encode()
        return money.webhook(t, body, money.sign(body))

    @app.post("/dev/clock")
    @public
    def dev_clock(body: dict = Body()):
        clock.set(datetime.fromisoformat(body["now"]))
        return {"now": clock.now(), "jobs": jobs.tick()}


@app.get("/", include_in_schema=False)
@public
def home():
    return RedirectResponse("/app/")


if WEB.exists():
    app.mount("/app", StaticFiles(directory=WEB, html=True), name="web")
