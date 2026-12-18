"""Browser regression test for the 12-pin cap error on the GM home (U572).

Covers:
- Pinning 12 links, then a 13th, shows one cap error inside #home-pinned.
- Trying the 13th again still shows exactly one error.
- Unpinning one pinned link removes the error.

Run with: uv run pytest -m browser accounts/tests/test_home_pins_browser.py
"""

import pytest
from playwright.sync_api import sync_playwright

from accounts.tests.test_shortcuts_browser import (
    DEMO_CLUB_SLUG,
    _login,
    _seed_demo,
)

PIN_PATH = f"/c/{DEMO_CLUB_SLUG}/accounts/home/pins/pin/"
UNPIN_PATH = f"/c/{DEMO_CLUB_SLUG}/accounts/home/pins/unpin/"


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U572")
def test_pin_cap_error_shows_once_inside_pinned_section(live_server):
    """Pin 12, try a 13th twice: one alert inside #home-pinned. Unpin one: none."""
    _seed_demo()
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            _login(page, live_server)

            page.goto(f"{live_server.url}/c/{DEMO_CLUB_SLUG}/")
            page.wait_for_load_state("networkidle")

            # Open the "All tools" list.
            page.locator("details.wm-home-tools > summary").click()
            tools = page.locator("details.wm-home-tools")

            def pin_one():
                pin_btn = tools.locator('button[aria-label^="Pin "]').first
                assert pin_btn.count() > 0, "ran out of links to pin"
                with page.expect_response(f"**{PIN_PATH}"):
                    pin_btn.click()
                page.wait_for_timeout(200)

            # Pin 12 distinct links.
            for _ in range(12):
                pin_one()

            # Try a 13th link twice.
            for _ in range(2):
                pin_one()

            # Exactly one alert on the page, and it is inside #home-pinned.
            alert = page.locator('#home-pinned [role="alert"]')
            assert alert.count() == 1, "expected one alert inside #home-pinned"
            assert "You can pin 12 links" in alert.first.inner_text()
            assert page.locator('[role="alert"]').count() == 1

            # Unpin one pinned link: the swapped section has no error.
            unpin_btn = page.locator('#home-pinned button[aria-label^="Unpin "]').first
            assert unpin_btn.count() > 0, "no unpin button inside #home-pinned"
            with page.expect_response(f"**{UNPIN_PATH}"):
                unpin_btn.click()
            page.wait_for_timeout(200)
            assert page.locator('[role="alert"]').count() == 0
        finally:
            context.close()
            browser.close()

    assert not errors, f"Unexpected page errors: {errors}"
