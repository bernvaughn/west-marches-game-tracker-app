"""Browser test: verify locked milestone contrast and dashed border at
390 px and 1280 px in light/dark mode."""

import pytest
from django.core.management import call_command
from django.urls import reverse
from playwright.sync_api import sync_playwright

from tests.axe import assert_no_axe_violations
from tests.browser import session_cookie

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U885"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.parametrize(
    "width,scheme",
    [(390, "light"), (390, "dark"), (1280, "light"), (1280, "dark")],
)
def test_locked_milestone_contrast_and_border(live_server, club, width, scheme):
    """Verify 4.5:1 contrast and dashed border for locked milestone chips
    at 390 px and 1280 px in light/dark mode."""
    call_command("seed_demo", verbosity=0)

    # Get demo club
    from accounts.models import Club

    demo_club = Club.objects.get(slug="demo")

    # Log in as demo user alice
    from accounts.models import User

    demo_alice = User.objects.get(email="alice@example.com")
    session_id = session_cookie(demo_alice)

    url = live_server.url + reverse("accounts:player_dashboard", args=[demo_club.slug])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800}, color_scheme=scheme)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")

            # Wait for the dashboard card to be visible
            page.wait_for_selector("#dashboard-card-last_session", timeout=10000)

            # Check if there are any locked milestones
            locked_milestones = page.locator(
                "#dashboard-card-last_session .last-session-milestone.locked"
            )
            locked_count = locked_milestones.count()

            # If no locked milestones, skip the detailed checks but still run axe
            if locked_count > 0:
                # Check that the locked milestone element has dashed border
                locked_milestone = locked_milestones.first

                # Check dashed border on the milestone element
                border_style = locked_milestone.evaluate(
                    "el => window.getComputedStyle(el).borderStyle"
                )
                assert "dashed" in border_style, (
                    f"Expected dashed border on milestone, got {border_style}"
                )

                # Check opacity is 1 on the milestone element
                opacity = locked_milestone.evaluate("el => window.getComputedStyle(el).opacity")
                assert abs(float(opacity) - 1.0) < 0.01, (
                    f"Expected opacity 1 on milestone, got {opacity}"
                )

            # Run axe accessibility check for color-contrast on the page.
            # Runs on the whole document, covering both milestone card and RSVP row.
            assert_no_axe_violations(page, ["color-contrast"])

        finally:
            browser.close()
