"""Browser tests for the failed-request toast (U445)."""

import pytest
from browser_env import wait_for_expression
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User

pytestmark = [pytest.mark.story("U445"), pytest.mark.browser]

PROBE_JS = """
() => {
  const wrap = document.createElement("div");
  wrap.innerHTML = `
    <button id="probe" hx-get="/__probe__/" hx-target="#probe-out">Probe</button>
    <div id="probe-out"></div>
    <button id="probe-modal" hx-get="/__probe__/"
            hx-target="#app-modal .modal-content">Probe modal</button>`;
  document.body.appendChild(wrap);
  htmx.process(wrap);
}
"""

CASES = [
    (403, "You do not have permission to do that."),
    (404, "That item no longer exists. Reload the page."),
    (429, "Too many attempts. Wait a moment and try again."),
    (500, "Something went wrong. Reload the page and try again."),
    (0, "Could not reach the server. Check your connection and try again."),
]


def _session_id():
    client = Client()
    client.force_login(User.objects.get(email="alice@example.com"))
    return client.cookies["sessionid"].value


def _fulfill(status):
    return lambda route, request: route.fulfill(status=status, body="x")


def _open(pw, live_server, viewport, session_id):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport=viewport)
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + reverse("accounts:player_dashboard", args=["demo"]))
    page.wait_for_load_state("networkidle")
    page.evaluate(PROBE_JS)
    return browser, page


@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_failed_request_outside_modal_shows_toast(viewport, transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    from playwright.sync_api import sync_playwright

    session_id = _session_id()

    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, viewport, session_id)
        try:
            for status, text in CASES:
                if status == 0:
                    page.route("**/__probe__/", lambda route: route.abort())
                else:
                    page.route("**/__probe__/", _fulfill(status))
                page.focus("#probe")
                page.keyboard.press("Enter")
                toast = page.locator(".wm-toast-danger .wm-toast-message", has_text=text)
                toast.wait_for(timeout=5000)
                page.locator(".wm-toast-danger .wm-toast-close").first.focus()
                page.keyboard.press("Enter")
                wait_for_expression(page, "document.querySelectorAll('.wm-toast').length === 0")
                page.unroute("**/__probe__/")
        finally:
            browser.close()


def test_failed_modal_request_still_shows_modal_error(transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    from playwright.sync_api import sync_playwright

    session_id = _session_id()

    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, {"width": 1280, "height": 800}, session_id)
        try:
            page.route("**/__probe__/", lambda route: route.fulfill(status=500, body="x"))
            page.click("#probe-modal")
            page.locator("#app-modal .modal-title", has_text="Something went wrong").wait_for(
                timeout=5000
            )
            assert page.locator(".wm-toast").count() == 0
        finally:
            browser.close()
