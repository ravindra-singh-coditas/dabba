"""The real apps in a real Chrome. "No signal" means the server is actually unreachable."""
import re, socket, threading, time

import uvicorn
from playwright.sync_api import expect, sync_playwright

from conftest import *

pytestmark = pytest.mark.browser


class Server:
    def __init__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"

    def start(self):
        import dabba.api as m
        m.init_db = lambda: None
        self.s = uvicorn.Server(uvicorn.Config(m.app, port=self.port, log_level="error", timeout_graceful_shutdown=1))
        self.th = threading.Thread(target=self.s.run, daemon=True)
        self.th.start()
        while not self.s.started:
            time.sleep(0.02)

    def stop(self):
        self.s.should_exit = True
        self.th.join()


@pytest.fixture
def server(database):
    s = Server()
    s.start()
    yield s
    if s.th.is_alive():
        s.stop()


@pytest.fixture(scope="module")
def pw():
    with sync_playwright() as p:
        yield p


def launch(pw, folder):
    c = pw.chromium.launch_persistent_context(str(folder), channel="chrome", headless=True, viewport={"width": 390, "height": 800})
    c.set_default_timeout(8000)
    return c


def sign_in(page, server, user_id, role, name):
    page.goto(server.url + "/app/")
    page.evaluate("([t,r,n]) => Object.assign(localStorage,{token:t,role:r,name:n})", [run(accounts.open_session, user_id), role, name])
    page.reload()


def test_tc_acc_06_each_role_has_its_own_app(w, server, pw, tmp_path):
    c = w.cook()
    ids = {"customer": w.customer(), "rider": w.staff("rider"), "ops": w.ops, "finance": w.fin}
    phone = lambda uid: core.decrypt(val("SELECT phone_enc FROM users WHERE id=%s", uid))
    people = {r: phone(u["id"] if isinstance(u, dict) else u) for r, u in ids.items()} | {"cook": phone(val("SELECT user_id FROM cooks WHERE id=%s", c))}
    homes = {"customer": "Find your cook", "cook": "Can't cook today", "rider": "No route yet for today.", "ops": "Needs attention", "finance": "Books"}
    ctx = launch(pw, tmp_path)
    page = ctx.new_page()
    for role, number in people.items():
        page.goto(server.url + "/app/")
        page.get_by_label("Mobile number").fill(number)
        page.get_by_role("button", name="Send code").click()
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_text(homes[role]).first).to_be_visible()
        for other, text in homes.items():
            if other != role:
                assert page.get_by_text(text, exact=True).count() == 0, (role, text)
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_label("Mobile number")).to_be_visible()
    ctx.close()


def test_tc_del_01_03_and_e2e_03_the_basement(w, server, pw, tmp_path):
    c = w.cook()
    for i in range(12):
        w.subscribe(w.customer(name=f"Guest{i}"), c)
    w.nightly(JUN1)
    w.time(JUN1, "11:30")
    rider, r = w.route(JUN1, c)
    ctx = launch(pw, tmp_path)
    page = ctx.new_page()
    sign_in(page, server, rider, "rider", "Rider")
    page.get_by_role("button", name="Picked up").click()
    expect(page.locator("#received")).to_contain_text("1 received")
    page.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    page.reload()
    expect(page.locator("[data-stop]")).to_have_count(13)

    server.stop()                                    # into the basement
    w.time(JUN1, "12:20")
    t0 = time.perf_counter()
    for i in range(1, 7):
        page.get_by_role("button", name="Delivered").first.click()
        expect(page.locator("#saved")).to_contain_text(f"{i} saved on phone", timeout=1000)
    assert (time.perf_counter() - t0) / 6 < 1
    expect(page.locator("#net")).to_contain_text("No signal", timeout=5000)
    assert val("SELECT count(*) FROM meals WHERE status='delivered'") == 0

    ctx.close()                                      # the phone restarts, still with no signal
    ctx = launch(pw, tmp_path)
    page = ctx.new_page()
    page.goto(server.url + "/app/")
    expect(page.locator("#saved")).to_contain_text("6 saved on phone")
    for i in range(7, 13):
        page.get_by_role("button", name="Delivered").first.click()
        expect(page.locator("#saved")).to_contain_text(f"{i} saved on phone", timeout=1000)

    w.time(JUN1, "13:40")                            # signal returns over an hour later
    server.start()
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator("#saved")).to_contain_text("0 saved on phone", timeout=20000)
    expect(page.locator("#received")).to_contain_text("13 received")
    ms = w.meals(date=JUN1)
    assert [m["status"] for m in ms] == ["delivered"] * 12
    assert val("SELECT count(*) FROM delivery_events WHERE type='dropped'") == 12 and val("SELECT count(*) FROM journal WHERE kind='meal'") == 12
    ctx.close()


def test_customer_cook_and_ops_screens(w, server, pw, tmp_path):
    c = w.cook()
    b = w.cook("Farah", standby=3, km=1)
    ctx = launch(pw, tmp_path)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "409" not in m.text and "422" not in m.text else None)
    page.goto(server.url + "/app/")
    page.get_by_label("Mobile number").fill("9822222222")
    page.get_by_role("button", name="Send code").click()
    page.get_by_label("Your name").fill("Asha <b>")
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("button", name="Add person").click()
    expect(page.locator("#toast")).to_contain_text("allergies this person has")   # the question cannot be skipped
    page.get_by_label("None").check()
    page.get_by_role("button", name="Add person").click()
    page.get_by_label("Label").fill("Office")
    page.get_by_label("Full address").fill("1 Example Road")
    page.get_by_label("Latitude").fill("18.5204")
    page.get_by_label("Longitude").fill("73.8567")
    page.get_by_role("button", name="Save address").click()
    page.locator(f"[data-cook='{c}']").get_by_role("button", name="Choose").click()
    page.get_by_role("button", name="Pay and subscribe").click()
    page.get_by_role("button", name="Pay (test)").click()
    first = page.locator("[data-date='2027-06-01']")
    expect(first).to_contain_text("Free changes until")
    expect(first).to_contain_text("Rajma chawal")
    page.locator("[data-date='2027-06-02'] summary").click()
    page.locator("[data-date='2027-06-02']").get_by_role("button", name="Skip").click()
    expect(page.locator("#toast")).to_contain_text("Rs 120 added to your credit")
    assert w.meals(date=D(2))[0]["status"] == "skipped"

    w.nightly(JUN1)
    w.time(JUN1, "07:00")
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_label("Mobile number")).to_be_visible()
    sign_in(page, server, val("SELECT user_id FROM cooks WHERE id=%s", c), "cook", "Sunita")
    expect(page.locator("#count")).to_contain_text("1")
    page.get_by_role("button", name="Can't cook today").click()
    page.get_by_role("button", name="Can't cook today").click()               # confirmed in place
    expect(page.get_by_text("You are not cooking this day")).to_be_visible()
    assert w.meals(date=JUN1)[0]["cook_id"] == b
    page.get_by_role("button", name="हिन्दी").click()
    expect(page.get_by_text("इस दिन आप खाना नहीं बना रहे")).to_be_visible()
    page.get_by_role("button", name="साइन आउट").click()
    expect(page.get_by_label("Mobile number")).to_be_visible()

    page.set_viewport_size({"width": 1200, "height": 900})
    sign_in(page, server, w.ops, "ops", "Rahul's team")
    expect(page.locator("#alerts")).to_contain_text("can't cook: 1 of 1 meals moved")
    page.get_by_role("button", name="Mark done").click()
    expect(page.locator("#toast")).to_contain_text("Say why")
    page.locator("#alerts").get_by_label("Reason").fill("Spoke to Sunita")
    page.get_by_role("button", name="Mark done").click()
    expect(page.get_by_text("Nothing needs you right now.")).to_be_visible()
    assert not errors, errors
    ctx.close()
