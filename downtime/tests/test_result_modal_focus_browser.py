"""The downtime result pop-up keeps focus, returns it on close, and the sound button has state."""

import time

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User
from tests.axe import assert_no_axe_violations

pytestmark = [pytest.mark.browser, pytest.mark.story("U890")]

BAKERY = "Work at a bakery"
JOB_BUTTON = f'li.wm-chalk-job:has(h3:has-text("{BAKERY}")) form[hx-post] button[type=submit]'
IN_MODAL = "document.getElementById('app-modal').contains(document.activeElement)"
SETTLED = "!!document.querySelector('#app-modal [data-wheel-result]:not([data-result-url])')"


def _wait_for(page, expression, timeout=15.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _open(pw, live_server, **ctx):
    browser = pw.chromium.launch()
    context = browser.new_context(**ctx)
    context.add_cookies(
        [{"name": "sessionid", "value": live_server.session_id, "url": live_server.url}]
    )
    page = context.new_page()
    page.goto(f"{live_server.url}/c/demo/downtime/")
    page.wait_for_load_state("networkidle")
    return browser, page


def _take_job(page):
    page.focus(JOB_BUTTON)
    page.keyboard.press("Enter")
    page.wait_for_selector("#app-modal [data-downtime-wheel]", state="attached")
    _wait_for(page, IN_MODAL)


@pytest.fixture
def demo(transactional_db, live_server):
    """Seed the demo club and keep alice's session id (the ORM is closed inside Playwright)."""
    call_command("seed_demo", verbosity=0)
    client = Client()
    client.force_login(User.objects.get(email="alice@example.com"))
    live_server.session_id = client.cookies["sessionid"].value


def test_focus_stays_and_returns(demo, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, viewport={"width": 1280, "height": 800})
        try:
            _take_job(page)
            _wait_for(page, SETTLED)
            _wait_for(page, IN_MODAL)
            page.keyboard.press("Escape")
            _wait_for(page, "!document.querySelector('#app-modal').classList.contains('show')")
            _wait_for(
                page,
                "document.activeElement.matches("
                "'li.wm-chalk-job form[hx-post] button[type=submit]')"
                " && document.activeElement.closest('li').querySelector('h3')"
                f".textContent.includes('{BAKERY}')",
            )
        finally:
            browser.close()


def test_spin_again_and_sound_button(demo, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, viewport={"width": 1280, "height": 800})
        try:
            _take_job(page)
            _wait_for(page, SETTLED)
            sound = page.locator("#app-modal [data-sound-toggle]")
            assert sound.get_attribute("role") == "switch"
            before = sound.get_attribute("aria-checked")
            assert before in ("true", "false")
            sound.click()
            assert sound.get_attribute("aria-checked") != before
            assert sound.text_content().strip() in ("Sound: on", "Sound: off")
            page.focus("#app-modal .wm-watch-again")
            page.keyboard.press("Enter")
            page.wait_for_timeout(300)
            _wait_for(page, SETTLED)
            _wait_for(page, IN_MODAL)
        finally:
            browser.close()


def test_reduced_motion_focus_inside(demo, live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, viewport={"width": 1280, "height": 800}, reduced_motion="reduce"
        )
        try:
            _take_job(page)
            _wait_for(page, SETTLED)
            _wait_for(page, IN_MODAL)
        finally:
            browser.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_axe_open_popup(demo, live_server, width, scheme):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, viewport={"width": width, "height": 800}, color_scheme=scheme
        )
        try:
            _take_job(page)
            _wait_for(page, SETTLED)
            assert_no_axe_violations(page, ["aria-allowed-attr", "button-name"])
        finally:
            browser.close()


CONTRAST_JS = """
() => {
  const parse = (c) => c.match(/[\\d.]+/g).map(Number);
  const lum = ([r, g, b]) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const background = (el) => {
    for (let n = el; n; n = n.parentElement) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c.length < 4 || c[3] > 0.9) return c;
    }
    return [255, 255, 255];
  };
  const out = {};
  for (const p of document.querySelectorAll('#app-modal [data-reveal-gains] p')) {
    const text = p.textContent.trim();
    const key = text.startsWith('Spent:') ? 'spent'
      : text.startsWith('You earned') ? 'earned' : null;
    if (!key) continue;
    const a = lum(parse(getComputedStyle(p).color)), b = lum(background(p));
    out[key] = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  }
  return out;
}
"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("size", [(320, 700), (390, 800), (844, 390)])
def test_result_lines_have_contrast(demo, live_server, scheme, size):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(
            pw,
            live_server,
            viewport={"width": size[0], "height": size[1]},
            color_scheme=scheme,
        )
        try:
            _take_job(page)
            _wait_for(page, SETTLED)
            page.wait_for_timeout(1500)
            ratios = page.evaluate(CONTRAST_JS)
            assert "spent" in ratios
            for key, ratio in ratios.items():
                assert ratio >= 4.5, f"{key} line contrast {ratio:.2f} in {scheme} at {size}"
        finally:
            browser.close()
