"""TC-NFR-01: 50 cooks and 6,000 meals in one day, against a separate server process."""
import os, random, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

import httpx

from conftest import *

pytestmark = pytest.mark.load


def test_tc_nfr_01_launch_load(w, database):
    cs = [w.cook(f"C{i}", limit=150, standby=10, km=0.05 * i) for i in range(50)]
    diet = {k: core.encrypt(d) for k, d in (("any", ANY), ("jain", JAIN), ("nut", PEANUT))}
    enc = core.encrypt("1 Example Road")
    now = clock.now()
    with core.tx() as t:
        t.execute("INSERT INTO users (role,name,phone_hash,phone_enc,created_at) SELECT 'customer','Person '||g,'load'||g,'x',%s FROM generate_series(1,2000) g", (now,))
        t.execute("INSERT INTO households (payer_id) SELECT id FROM users WHERE phone_hash LIKE 'load%%' ORDER BY id")
        t.execute("INSERT INTO members (household_id,name,diet_enc) SELECT h.id,'M'||k,CASE WHEN h.id%%10=0 THEN %s WHEN h.id%%10=1 THEN %s ELSE %s END FROM households h, generate_series(1,3) k", (diet["jain"], diet["nut"], diet["any"]))
        t.execute("INSERT INTO addresses (household_id,label,text_enc,text_hash,lat,lon,deliverable) SELECT id,'Office',%s,id::text,18.5204,73.8567,true FROM households", (enc,))
        t.execute("""INSERT INTO subscriptions (household_id,cook_id,address_id,price_paise,status,start_date,end_date,total_paise,credit_used_paise,member_ids,created_at)
            SELECT h.id,(%s::bigint[])[1+h.id%%50],a.id,12000,'active','2027-06-01','2027-06-30',0,0,(SELECT array_agg(id) FROM members m WHERE m.household_id=h.id),%s FROM households h JOIN addresses a ON a.household_id=h.id""", (cs, now))
        t.execute("""INSERT INTO meals (subscription_id,household_id,member_id,date,cook_id,address_id,sub_price_paise,price_paise,cook_price_paise,status)
            SELECT s.id,s.household_id,u,d::date,s.cook_id,s.address_id,12000,12000,12000,'planned' FROM subscriptions s, unnest(s.member_ids) u, generate_series('2027-06-01'::date,'2027-06-04'::date,'1 day') d""")
        cooks.ensure_days(t, cs, [D(1), D(2), D(3), D(4)])
        t.execute("UPDATE cook_days d SET reserved=(SELECT count(*) FROM meals m WHERE m.cook_id=d.cook_id AND m.date=d.date)")
        toks = {}
        for r in rows(t, "SELECT s.id sid,h.payer_id FROM subscriptions s JOIN households h ON h.id=s.household_id ORDER BY s.id LIMIT 900"):
            toks[r["sid"]] = accounts.open_session(t, r["payer_id"])
    assert val("SELECT count(*) FROM meals WHERE date=%s", JUN1) == 6000
    w.time(date(2027, 5, 31), "20:05")
    t0 = time.perf_counter()
    res = jobs.run_daily("create_orders", date(2027, 5, 31))
    job = time.perf_counter() - t0
    assert res["confirmed"] == 6000

    w.time(JUN1, "11:00")
    riders = []
    for i in range(0, 50, 2):
        rid, r = w.route(JUN1, cs[i], cs[i + 1])
        riders.append((run(accounts.open_session, rid), [s["id"] for s in w.stops(r, "drop")]))
    url = ADMIN.rsplit("/", 1)[0] + "/" + DB
    port = 8123
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "dabba.api:app", "--port", str(port), "--log-level", "error"], env={**os.environ, "DABBA_DATABASE_URL": url, "DABBA_ENV": "dev"})
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                httpx.get(base + "/health")
                break
            except httpx.HTTPError:
                time.sleep(0.1)
        def calls(client, items):
            out = []
            for m, path, tok, body in items:
                a = time.perf_counter()
                r = client.request(m, path, json=body, headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": str(uuid.uuid4())})
                out.append(time.perf_counter() - a)
                assert r.status_code == 200, r.text
                if "results" in r.text:
                    assert all(x["status"] == "received" for x in r.json()["results"]), r.text
            return out
        def blast(items, n=16):
            random.Random(3).shuffle(items)
            t0 = time.perf_counter()
            with ThreadPoolExecutor(n) as ex, httpx.Client(base_url=base, timeout=30, limits=httpx.Limits(max_connections=n)) as cl:
                ts = sorted(x for f in [ex.submit(calls, cl, items[i::n]) for i in range(n)] for x in f.result())
            el = time.perf_counter() - t0
            return ts[int(len(ts) * .95)] * 1000, len(ts) / el
        httpx.post(base + "/dev/clock", json={"now": at(D(1), "19:50").isoformat()}, timeout=120)
        rush = blast([x for s, tok in toks.items() for x in (("GET", "/subscriptions", tok, None), ("POST", f"/subscriptions/{s}/changes", tok, {"type": "skip", "date": "2027-06-02"}))])
        httpx.post(base + "/dev/clock", json={"now": at(JUN1, "12:30").isoformat()}, timeout=120)
        when = at(JUN1, "12:30").isoformat()
        lunch = blast([("POST", "/delivery-events:batch", tok, {"events": [dict(event_id=str(uuid.uuid4()), type="dropped", device_time=when, stop_id=s)]}) for tok, stops in riders for s in stops])
    finally:
        srv.terminate()
        srv.wait()
    print(f"\norder job {job:.1f}s; cutoff rush p95 {rush[0]:.0f}ms at {rush[1]:.0f}/s; lunch p95 {lunch[0]:.0f}ms at {lunch[1]:.0f}/s")
    assert val("SELECT count(*) FROM meals WHERE status='delivered'") == 6000 and val("SELECT sum(amount_paise) FROM journal_lines") == 0
    assert job < 300 and rush[0] < 500 and lunch[0] < 500
