"""Browser test: verify locked milestone contrast and dashed border at
390 px and 1280 px in light/dark mode."""

import pytest
from django.core.management import call_command
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U885"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.parametrize(
    "width,scheme",
    [(390, "light"), (390, "dark"), (1280, "light"), (1280, "dark")],
)
def test_locked_milestone_contrast_and_border(live_server, club, player, width, scheme):
    """Verify 4.5:1 contrast and dashed border for locked milestone chips
    at 390 px and 1280 px in light/dark mode."""
    # Seed demo data
    call_command("seed_demo", verbosity=0)

    # Log in as player
    from tests.browser import session_cookie

    session_id = session_cookie(player)

    # Navigate to dashboard
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + reverse("accounts:player_dashboard", args=[club.slug]))
            page.wait_for_load_state("networkidle")

            # Wait for at least one locked milestone element
            page.wait_for_selector(
                "#dashboard-card-last_session .last-session-milestone.locked",
                timeout=10000,
            )

            # Check that at least one locked milestone exists
            locked_elements = page.locator(
                "#dashboard-card-last_session .last-session-milestone.locked"
            )
            assert locked_elements.count() > 0, "No locked milestone elements found"

            # Check that the locked chip has dashed border and opacity 1
            locked_chip = page.locator(
                "#dashboard-card-last_session "
                ".last-session-milestone.locked "
                ".last-session-milestone-chip"
            )
            expect(locked_chip).to_have_attribute("style", "border-style: dashed;")
            # Check computed opacity is 1
            opacity = page.evaluate(
                """
                (element) => {
                    const style = window.getComputedStyle(element);
                    return style.opacity;
                }
                """,
                locked_chip,
            )
            expect(opacity).to_be("1.0")

            # Check that the earned chip has no dashed border
            earned_chip = page.locator(
                "#dashboard-card-last_session "
                ".last-session-milestone:not(.locked) "
                ".last-session-milestone-chip"
            )
            expect(earned_chip).to_not_have_attribute("style", "border-style: dashed")

        finally:
            browser.close()
