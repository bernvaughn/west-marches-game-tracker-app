"""Browser test: a map tile pop-up opens again after it is closed.

Run with: uv run pytest -m browser map/tests/test_tile_modal_reopen_browser.py
"""

import time

import pytest
from django.core.management import call_command

from accounts.models import User
from tests.browser import new_page, session_cookie

CLOSED = "document.getElementById('app-modal').classList.contains('show') === false"
CLOSERS = ["x", "footer", "escape"]


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


@pytest.mark.browser
@pytest.mark.story("U1068")
@pytest.mark.parametrize("closer", CLOSERS)
@pytest.mark.parametrize("width", [1280, 390])
def test_tile_modal_reopens_after_close(transactional_db, live_server, width, closer):
    call_command("seed_demo", verbosity=0)
    session_id = session_cookie(User.objects.get(email="alice@example.com"))

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/demo/map/")
            page.wait_for_load_state("networkidle")
            page.get_by_text("The Marches").first.click()
            page.wait_for_load_state("networkidle")
            cell = page.locator('a[aria-label^="Tile (1, 0)"]')
            for _ in range(3):
                cell.click()
                page.wait_for_selector("#app-modal.show", timeout=5000)
                assert "(1, 0)" in page.locator("#app-modal .modal-header").first.inner_text()
                if closer == "x":
                    page.locator("#app-modal .btn-close").click()
                elif closer == "footer":
                    page.locator("#app-modal .modal-footer [data-bs-dismiss]").first.click()
                else:
                    page.keyboard.press("Escape")
                _wait_for(page, CLOSED)
        finally:
            browser.close()
