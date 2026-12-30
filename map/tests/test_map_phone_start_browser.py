"""Browser test: the map box opens centered on the view center.

Run with: uv run pytest -m browser map/tests/test_map_phone_start_browser.py
"""

import time

import pytest
from django.core.management import call_command

from accounts.models import User
from tests.browser import new_page, session_cookie

BOX = "document.querySelector('.hexmap--fit')"
OFFSET = f"""(() => {{
  const t = document.querySelector('a[aria-label^="Tile (0, 0)"] polygon').getBoundingClientRect();
  const b = {BOX}.getBoundingClientRect();
  return [t.left + t.width / 2 - (b.left + b.width / 2),
          t.top + t.height / 2 - (b.top + b.height / 2)];
}})()"""
HINT_HIDDEN = "document.querySelector('.hexmap-hint').hidden"


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _open_map(page, live_server):
    page.goto(f"{live_server.url}/c/demo/map/")
    page.wait_for_load_state("networkidle")
    page.get_by_text("The Marches").first.click()
    page.wait_for_load_state("networkidle")


@pytest.mark.browser
@pytest.mark.story("U2390")
def test_phone_map_opens_centered(transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    session_id = session_cookie(User.objects.get(email="alice@example.com"))

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=375)
        try:
            _open_map(page, live_server)
            _wait_for(page, f"{BOX}.scrollLeft > 0")
            dx, dy = page.evaluate(OFFSET)
            assert abs(dx) < 30 and abs(dy) < 30
            assert page.evaluate(HINT_HIDDEN) is False
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            sizes = page.evaluate(
                "[...document.querySelectorAll('.pan-links .btn')]"
                ".map(b => [b.offsetWidth, b.offsetHeight])"
            )
            assert all(w >= 44 and h >= 44 for w, h in sizes)
            page.locator(".pan-links .pan-e").click()
            page.wait_for_load_state("networkidle")
            _wait_for(page, f"{BOX}.scrollLeft > 0")
            dx, dy = page.evaluate(
                f"(() => {{ const b = {BOX}; return [b.scrollLeft"
                " - (b.scrollWidth - b.clientWidth) / 2, 0]; })()"
            )
            assert abs(dx) <= 2
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U2390")
def test_wide_map_hides_hint(transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    session_id = session_cookie(User.objects.get(email="alice@example.com"))

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=1280)
        try:
            _open_map(page, live_server)
            _wait_for(page, HINT_HIDDEN)
            assert page.evaluate(f"{BOX}.scrollWidth <= {BOX}.clientWidth + 1")
        finally:
            browser.close()
