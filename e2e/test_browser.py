"""End-to-end checks in a real browser against a real server: what a user sees when things go right and wrong.

    python -m playwright install chromium      # once
    python -m pytest e2e -q

E2E_CHANNEL=chrome uses an installed Chrome. E2E_BASE_URL=http://127.0.0.1:8000 tests a server that is already running,
such as the container (start it with CRE_PREDICT_RATE_PER_MIN=0: the suite sends more requests than a person would).
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OK_ESTIMATE = re.compile(r"^\d+%$")

# Machines without a GPU render WebGL in software on every core, which starves the server and the page under test.
# Only the first test uses the real 3D scene; the others get this stand-in with the same interface.
SCENE_STUB = """
export class HeartScene {
  constructor() { this.ready = Promise.resolve(); }
  setProbabilities() {} select() {} setView() {} setBeat() {} setLabels() {} setTorso() {}
  beatClock() { return null; }
}
export class StoryScene {
  constructor() { this.pose = { scale: 1 }; this.spinAngle = 0; }
  async load() {}
  setProbabilities() {} setFocus() {} setReveal() {}
  beatClock() { return null; }
}
"""


def without_3d(page):
    for name in ("heart-scene.js", "story-scene.js"):
        page.route(f"**/{name}", lambda r: r.fulfill(content_type="text/javascript", body=SCENE_STUB))


@pytest.fixture(scope="session")
def base_url():
    if running := os.getenv("E2E_BASE_URL"):
        yield running.rstrip("/")
        return
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "CRE_PREDICT_RATE_PER_MIN": "0", "CRE_LOG_LEVEL": "WARNING"}
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app", "--port", str(port), "--no-access-log"],
                              cwd=ROOT, env=env)
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 240   # a first start compiles and scans every library
        while True:
            try:
                urllib.request.urlopen(f"{url}/health", timeout=2).close()  # noqa: S310 - fixed http URL
                break
            except OSError:
                if server.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("the server did not become healthy") from None
                time.sleep(0.5)
        yield url
    finally:
        server.terminate()
        server.wait(timeout=20)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.getenv("E2E_CHANNEL") or None,
                              args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url, request):
    """A fresh page that fails the test on script errors, CSP violations or any request to another host."""
    context = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="reduce", base_url=base_url)
    page = context.new_page()
    if "real_3d" not in request.keywords:
        without_3d(page)
    problems = []
    page.on("pageerror", lambda e: problems.append(f"script error: {e}"))
    page.on("console", lambda m: problems.append(f"console: {m.text}")
            if m.type == "error" and "Failed to load resource" not in m.text else None)
    page.on("request", lambda r: problems.append(f"third-party request: {r.url}")
            if not r.url.startswith((base_url, "data:", "blob:")) else None)
    yield page
    context.close()
    assert not problems, problems


def open_explorer(page):
    page.goto("/app.html")
    expect(page.locator(".hero .value")).to_have_text(OK_ESTIMATE, timeout=30_000)


def stale(page):
    return page.locator("#stale-banner")


@pytest.mark.real_3d
def test_explorer_shows_a_full_result(page):
    open_explorer(page)
    expect(page.locator(".sum-chip .sv")).to_have_text([OK_ESTIMATE] * 4)
    expect(page.locator(".vcard")).to_have_count(3)
    expect(stale(page)).to_be_hidden()
    expect(page.locator("#example-desc")).to_contain_text("used to train the models")
    expect(page.locator("#pane-results")).to_contain_text("not flagged does not rule out disease")
    expect(page.locator("#viewer-loading")).to_have_count(0, timeout=60_000)
    assert page.locator("#canvas-wrap canvas").count() == 1


def test_rejected_or_missing_input_marks_the_result_out_of_date(page):
    open_explorer(page)
    age = page.locator("#f-Age")
    good = age.input_value()
    age.fill("300")
    expect(stale(page)).to_contain_text("Out of date", timeout=10_000)
    expect(page.locator('.field[data-key="Age"] .err')).to_contain_text("less than or equal to 100")
    age.fill(good)
    expect(stale(page)).to_be_hidden(timeout=10_000)
    age.fill("")
    expect(stale(page)).to_contain_text("missing", timeout=10_000)
    age.fill(good)
    expect(stale(page)).to_be_hidden(timeout=10_000)


def test_service_failure_marks_the_result_and_recovers(page):
    open_explorer(page)
    page.route("**/predict", lambda r: r.fulfill(status=500, json={"detail": "x", "request_id": "abc"}))
    page.locator("#f-Weight").fill("90")
    expect(stale(page)).to_contain_text("could not be updated", timeout=10_000)
    expect(page.locator("#form-errors")).to_contain_text("abc")
    page.unroute("**/predict")
    page.locator("#f-Weight").fill("91")
    expect(stale(page)).to_be_hidden(timeout=10_000)
    expect(page.locator("#form-errors")).to_be_hidden()


def test_slow_answer_for_old_inputs_never_lands(page):
    """The first request is held back, a second one overtakes it, then the first is released."""
    open_explorer(page)
    held = []

    def hold_first(route):
        if held:
            route.continue_()
        else:
            held.append(route)

    page.route("**/predict", hold_first)
    page.locator("#f-Age").fill("31")
    expect(stale(page)).to_contain_text("updating", timeout=10_000)   # slow update is announced
    with page.expect_response("**/predict") as newer:
        page.locator("#f-Age").fill("80")
    expected = newer.value.json()["overall_cad"]["probability"]
    expect(page.locator(".hero .value")).to_have_text(f"{expected * 100:.0f}%")
    try:
        held[0].continue_()
    except Error:
        pass   # the page already cancelled it, which is the point
    page.wait_for_timeout(500)
    expect(page.locator(".hero .value")).to_have_text(f"{expected * 100:.0f}%")
    expect(stale(page)).to_be_hidden()
    expect(page.locator("#pane-results")).not_to_have_class(re.compile("loading"))


def test_clearing_a_field_cancels_the_request_in_flight(page):
    open_explorer(page)
    page.route("**/predict", lambda r: None)   # never answered
    page.locator("#f-Age").fill("40")
    page.wait_for_timeout(500)
    page.locator("#f-Age").fill("")
    expect(stale(page)).to_contain_text("missing", timeout=10_000)
    expect(page.locator("#pane-results")).not_to_have_class(re.compile("loading"))


def test_custom_threshold_is_announced_and_can_be_reset(page):
    open_explorer(page)
    page.evaluate("localStorage.setItem('thresholds', JSON.stringify({ LAD: 0.9 }))")
    page.reload()
    notice = page.locator(".notice", has_text="Custom thresholds")
    expect(notice).to_contain_text("LAD", timeout=30_000)
    notice.get_by_role("button", name="Use the defaults").click()
    expect(notice).to_have_count(0)
    assert page.evaluate("localStorage.getItem('thresholds')") is None


def test_tabs_work_from_the_keyboard(page):
    open_explorer(page)
    page.locator("#tab-results").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#tab-threshold")).to_be_focused()
    expect(page.locator("#pane-threshold")).to_be_visible()
    page.keyboard.press("End")
    expect(page.locator("#pane-evidence")).to_contain_text("equally well for everyone")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#pane-results")).to_be_visible()


def test_explanation_says_what_it_explains(page):
    open_explorer(page)
    page.locator("#tab-explain").click()
    expect(page.locator("#pane-explain")).to_contain_text("before calibration")


def test_phone_layout_keeps_the_safety_notes(page):
    page.set_viewport_size({"width": 375, "height": 812})
    open_explorer(page)
    expect(page.locator(".disclaimer")).to_be_visible()
    expect(page.locator(".viewer-note")).to_be_visible()
    expect(page.locator(".viewer-note")).to_contain_text("CC BY 4.0")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "no sideways scrolling"
    spill = "e => Math.max(...[...e.children].map(c => c.getBoundingClientRect().right)) - e.getBoundingClientRect().right"
    for chip in page.locator(".sum-chip").all():
        assert chip.evaluate(spill) <= -3, "the estimate runs into the edge of its chip"
    for button in ("#stage-btn", "#keys-btn"):
        box = page.locator(button).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 375, button


def test_landing_page_and_failed_what_if(page):
    page.goto("/")
    expect(page.locator("#readout-cad")).to_have_text(OK_ESTIMATE, timeout=30_000)
    expect(page.locator("#readout-note")).to_contain_text("training patient")
    expect(page.locator(".fp-row")).to_have_count(4)
    page.locator(".try-toggle").click()
    page.route("**/predict", lambda r: r.abort())
    page.locator('.try-chip[data-id="nonanginal"]').click()
    expect(page.locator("#readout-note")).to_contain_text("Could not update", timeout=10_000)


def test_example_payloads_match_what_the_form_sends(page, base_url):
    """The form must send every example value unchanged (a dropped or defaulted field would silently alter the patient)."""
    sent = []
    page.on("request", lambda r: sent.append(json.loads(r.post_data)) if r.url.endswith("/predict") else None)
    open_explorer(page)
    examples = page.evaluate("fetch('/example-patients').then(r => r.json())")["patients"]
    for ex in examples:
        with page.expect_response("**/predict"):
            page.select_option("#example-select", "")
            page.select_option("#example-select", ex["id"])
        features = {k: v for k, v in ex["features"].items() if k not in ("BMI", "Obesity")}
        assert sent[-1] == features, ex["title"]


def test_no_invented_probability_is_ever_shown(browser, base_url):
    """With animations on, the big number may only take values the service returned (no count-up in between)."""
    context = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="no-preference", base_url=base_url)
    page = context.new_page()
    without_3d(page)
    returned = set()
    page.on("response", lambda r: returned.add(f"{r.json()['overall_cad']['probability'] * 100:.0f}%")
            if r.url.endswith("/predict") and r.ok else None)
    page.add_init_script("""
        window.__shown = new Set();
        new MutationObserver(() => {
          for (const el of document.querySelectorAll('.hero .value')) window.__shown.add(el.textContent);
        }).observe(document, { subtree: true, childList: true, characterData: true });
    """)
    open_explorer(page)
    for age in ("35", "80"):
        with page.expect_response("**/predict"):
            page.locator("#f-Age").fill(age)
        page.wait_for_timeout(900)
    shown = set(page.evaluate("[...window.__shown]"))
    context.close()
    assert shown and shown <= returned, (shown, returned)


def test_answer_arriving_while_the_user_still_types_is_ignored(page):
    """The request for the first edit is answered inside the typing pause after a second edit: it must not be shown."""
    open_explorer(page)
    held = []

    def hold(route):
        answer = route.fetch().json()
        answer["overall_cad"]["probability"] = 0.1234   # unmistakable if it is ever displayed
        held.append((route, answer))

    page.route("**/predict", hold)
    page.locator("#f-Age").fill("31")
    while not held:
        page.wait_for_timeout(50)
    page.evaluate("""() => {
        window.__values = new Set();
        new MutationObserver(() => window.__values.add(document.querySelector('.hero .value')?.textContent))
          .observe(document.getElementById('pane-results'), { subtree: true, childList: true, characterData: true });
    }""")
    page.locator("#f-Age").fill("80")          # starts the 300 ms pause ...
    route, answer = held[0]
    try:
        route.fulfill(json=answer)             # ... and the answer for "31" arrives within it
    except Error:
        pass                                   # already cancelled by the page
    page.wait_for_timeout(1200)
    assert "12%" not in page.evaluate("[...window.__values]")


def test_editing_an_example_drops_its_label(page):
    open_explorer(page)
    page.select_option("#example-select", label="RCA-predominant pattern")
    expect(page.locator("#example-desc")).to_contain_text("Patient #")
    with page.expect_response("**/predict"):
        page.locator("#f-Weight").fill("95")
    expect(page.locator("#example-select")).to_have_value("")
    expect(page.locator("#example-desc")).to_contain_text("no longer the original patient")
    page.select_option("#example-select", label="RCA-predominant pattern")   # so it can be chosen again
    expect(page.locator("#example-desc")).to_contain_text("Patient #")


def test_early_input_is_not_replaced_by_the_start_up_example(page):
    page.route("**/example-patients", lambda r: (time.sleep(1.5), r.continue_()))
    page.goto("/app.html")
    expect(page.locator("#f-Weight")).not_to_have_value("")   # the starting values are visible, not blank
    page.locator("#f-Age").fill("44")
    expect(page.locator("#example-select option")).to_have_count(6, timeout=30_000)
    page.wait_for_timeout(500)
    expect(page.locator("#f-Age")).to_have_value("44")
    expect(page.locator(".hero .value")).to_have_text(OK_ESTIMATE)


def test_full_screen_3d_and_threshold_tab_show_out_of_date_too(page):
    open_explorer(page)
    page.locator("#stage-btn").click()
    expect(page.locator("#viewer-stale")).to_be_hidden()
    page.evaluate("""() => { const e = document.getElementById('f-Age'); e.value = '300';
                             e.dispatchEvent(new Event('input', { bubbles: true })); }""")
    expect(page.locator("#viewer-stale")).to_be_visible(timeout=10_000)
    page.locator("#stage-btn").click()
    page.locator("#tab-threshold").click()
    assert float(page.locator("#pane-threshold").evaluate("e => getComputedStyle(e).opacity")) < 0.6


def test_cut_off_answer_is_not_treated_as_a_result(page):
    open_explorer(page)
    page.route("**/predict", lambda r: r.fulfill(status=200, content_type="application/json", body='{"overall_cad":'))
    page.select_option("#example-select", label="Multi-vessel pattern")
    expect(stale(page)).to_contain_text("could not be updated", timeout=10_000)


def test_keyboard_focus_survives_selecting_a_vessel(page):
    open_explorer(page)
    page.locator(".vcard").nth(1).focus()
    page.keyboard.press("Enter")
    expect(page.locator(".vcard").nth(1)).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".vcard").nth(1)).to_be_focused()


def test_landing_shows_warnings_and_one_estimate_per_artery(page):
    page.goto("/")
    expect(page.locator("#readout-cad")).to_have_text(OK_ESTIMATE, timeout=30_000)
    expect(page.locator("#readout-warnings")).to_contain_text("RCA estimate is unreliable")
    page.locator(".try-toggle").click()
    with page.expect_response("**/predict"):
        page.locator('.try-chip[data-id="nonanginal"]').click()
    expect(page.locator("#readout-note")).to_contain_text("Adjusted")
    for i, sys_name in enumerate(("LAD", "LCX", "RCA")):
        shown = page.locator("#readout-rows .v").nth(i).inner_text()
        expect(page.locator(f'.step[data-sys="{sys_name}"] .meta')).to_contain_text(f"Example estimate {shown}")


def test_view_buttons_follow_the_selected_artery(page):
    """Selecting an artery turns the camera, so the pressed view button must be the view on screen."""
    open_explorer(page)
    pressed = page.locator('#view-buttons button[aria-pressed="true"]')
    expect(pressed).to_have_text("Anterior")
    page.keyboard.press("3")
    expect(pressed).to_have_text("Left lateral")
    page.keyboard.press("v")
    expect(pressed).to_have_text("Inferior")
    skeleton = page.locator("#toggle-torso")
    page.locator('#view-buttons [data-view="torso"]').click()
    expect(skeleton).to_be_checked()
    page.keyboard.press("2")   # leaving the chest view also puts its skeleton away
    expect(skeleton).not_to_be_checked()
    skeleton.check()           # switched on by hand, it stays
    page.locator('#view-buttons [data-view="posterior"]').click()
    expect(skeleton).to_be_checked()


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_pages_are_never_wider_than_the_screen(browser, base_url, width):
    """With animations on: cards slide in from the side and the marquee is wider than the page."""
    context = browser.new_context(viewport={"width": width, "height": 800}, reduced_motion="no-preference", base_url=base_url)
    page = context.new_page()
    without_3d(page)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    fits = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    page.goto("/")
    expect(page.locator(".try-toggle")).to_be_visible(timeout=30_000)
    assert page.evaluate(fits), "landing page"
    assert page.locator(".disclaimer-bar").bounding_box()["width"] > min(700, width * 0.8), "the safety note is squeezed"
    open_explorer(page)
    assert page.evaluate(fits), "explorer"
    context.close()
    assert not errors, errors


def test_playful_effects_never_change_the_estimates(browser, base_url):
    """Clicking the background gives an extra beat: decoration only, no new prediction, and the ring cleans up."""
    context = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="no-preference", base_url=base_url)
    page = context.new_page()
    without_3d(page)
    calls = []
    page.goto("/?effects=full")   # this machine may have no graphics card, which would switch them off
    expect(page.locator(".try-toggle")).to_be_visible(timeout=30_000)
    before = page.locator("#readout-rows").inner_text()
    page.on("request", lambda r: calls.append(r.url) if r.url.endswith("/predict") else None)
    page.wait_for_timeout(2500)   # the loader curtain has gone
    page.mouse.click(700, 130)
    expect(page.locator(".ripple")).to_have_count(1)
    expect(page.locator(".ripple")).to_have_count(0, timeout=5_000)
    assert page.locator("#readout-rows").inner_text() == before
    context.close()
    assert not calls


def test_light_mode_switches_the_decoration_off(browser, base_url):
    """Without a graphics card the looping effects would leave a few frames a second: they go, the content stays."""
    context = browser.new_context(viewport={"width": 1400, "height": 900}, reduced_motion="no-preference", base_url=base_url)
    page = context.new_page()
    without_3d(page)
    running = "document.getAnimations().filter(a => a.effect.getTiming().iterations === Infinity).length"
    page.goto("/app.html?effects=lite")
    expect(page.locator(".hero .value")).to_have_text(OK_ESTIMATE, timeout=30_000)
    assert page.evaluate(running) == 0
    page.goto("/?effects=lite")
    expect(page.locator("#readout-cad")).to_have_text(OK_ESTIMATE, timeout=30_000)
    assert page.evaluate(running) == 0
    expect(page.locator(".loader")).to_be_hidden()
    context.close()
