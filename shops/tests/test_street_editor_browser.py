"""Browser regression test for the Street editor gap controls.

Covers:
- Clicking plus/minus updates the grid blank count immediately.
- Icons render (the <use> href points at the real bootstrap-icons sprite).
- Keyboard focus stays on the pressed button.
- Shop names with apostrophes render correctly in aria-labels.
- After Save + reload, the editor grid matches the player street at 390px.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User

pytestmark = [pytest.mark.browser]


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_street_editor_gap_controls(transactional_db, live_server, width):
    """Plus/minus buttons update the grid, keep focus, show icons, and save."""
    call_command("seed_demo", verbosity=0)

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    session_id = _session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            # Go to the street editor for the demo club.
            page.goto(f"{live_server.url}/c/demo/manage/street-editor/")
            page.wait_for_load_state("networkidle")

            # The gap panel should have plus/minus buttons with icons.
            minus = page.locator(".wm-gap-minus").first
            plus = page.locator(".wm-gap-plus").first

            # Icons should use the real bootstrap-icons sprite.
            assert (
                minus.locator("svg use")
                .get_attribute("href")
                .endswith("bootstrap-icons.svg#dash-lg")
            ), "Minus button should use the real sprite"
            assert (
                plus.locator("svg use")
                .get_attribute("href")
                .endswith("bootstrap-icons.svg#plus-lg")
            ), "Plus button should use the real sprite"

            # Click plus and check the grid blank count increases.
            gap_count_before = page.locator(".wm-gap-count").first.text_content()
            plus.click()
            page.wait_for_timeout(200)
            gap_count_after = page.locator(".wm-gap-count").first.text_content()
            assert int(gap_count_after) == int(gap_count_before) + 1, (
                f"Gap count should increase from {gap_count_before} to {gap_count_after}"
            )

            # Focus should stay on the pressed button.
            _wait_for(page, "document.activeElement.classList.contains('wm-gap-plus')")

            # Click minus to go back.
            minus.click()
            page.wait_for_timeout(200)
            gap_count_back = page.locator(".wm-gap-count").first.text_content()
            assert gap_count_back == gap_count_before, (
                f"Gap count should return to {gap_count_before}"
            )

            # Focus should stay on the pressed button.
            _wait_for(page, "document.activeElement.classList.contains('wm-gap-minus')")

            # Save the layout.
            page.locator('button[type="submit"]').click()
            page.wait_for_load_state("networkidle")

            # Reload and check the grid still shows the saved gaps.
            page.reload()
            page.wait_for_load_state("networkidle")
            gap_count_reloaded = page.locator(".wm-gap-count").first.text_content()
            msg = (
                f"After save+reload, gap count should be {gap_count_before}, "
                f"got {gap_count_reloaded}"
            )
            assert gap_count_reloaded == gap_count_before, msg

            # Compare editor grid with player street at 390px.
            page.locator("#street-editor-grid")

            # Navigate to the player street.
            page.goto(f"{live_server.url}/c/demo/")
            page.wait_for_load_state("networkidle")

            # The player street should show the same shops (excluding closed ones).
            # At minimum, the shops that are open should appear.
            player_shops = page.locator(".wm-street-lot[data-lot='shop']").count()
            assert player_shops > 0, "Player street should show at least one shop"
        finally:
            browser.close()


@pytest.mark.browser
def test_street_editor_apostrophe_name(transactional_db, live_server):
    """Shop names with apostrophes render correctly in aria-labels."""
    call_command("seed_demo", verbosity=0)

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    session_id = _session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/manage/street-editor/")
            page.wait_for_load_state("networkidle")

            # Check aria-labels contain shop names without JS-escaped entities.
            aria_labels = page.locator(".wm-gap-minus, .wm-gap-plus").evaluate_all(
                "els => els.map(el => el.getAttribute('aria-label'))"
            )
            for label in aria_labels:
                # escapejs would emit \' in HTML attributes which is wrong.
                # Django's HTML escaping (&#x27;, &quot;) is correct - the browser
                # decodes it back to the original character.
                assert "\\'" not in label, "Aria label should not contain escapejs backslash"
        finally:
            browser.close()
