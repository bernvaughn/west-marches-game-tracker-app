"""Dashboard: locked milestones are readable and the Next-session RSVP buttons have contrast."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from accounts.models import User
from play_sessions.models import PlaySession
from tests.axe import assert_no_axe_violations
from tests.browser import session_cookie

CHIP = "#dashboard-card-last_session .last-session-milestone"
RSVP = "#dashboard-card-next_session .coming-up-row--next .btn-outline-success"
STYLE = "el => { const s = getComputedStyle(el); return [s.borderTopStyle, s.opacity]; }"


@pytest.mark.browser
@pytest.mark.story("U885")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_locked_milestones_and_rsvp_reach_contrast(transactional_db, live_server, width, scheme):
    call_command("seed_demo", verbosity=0)
    # The seed puts the Next session a day back; a past session has no RSVP.
    # Move it ahead so the Next row offers the RSVP buttons whatever the time of day.
    now = timezone.now()
    PlaySession.objects.filter(
        club__slug="demo",
        cancelled=False,
        starts_at__gte=now - timedelta(days=2),
        starts_at__lte=now,
    ).update(starts_at=now + timedelta(hours=2), ends_at=now + timedelta(hours=5))
    alice = User.objects.get(email="alice@example.com")
    session = session_cookie(alice)
    url = live_server.url + reverse("accounts:player_dashboard", args=["demo"])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844}, color_scheme=scheme)
        context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            page.wait_for_selector(f"{CHIP}.locked")
            page.wait_for_selector(RSVP)
            border, opacity = page.locator(f"{CHIP}.locked").first.evaluate(STYLE)
            assert (border, opacity) == ("dashed", "1")
            earned = page.locator(f"{CHIP}.earned")
            if earned.count():
                assert earned.first.evaluate(STYLE)[0] != "dashed"
            assert_no_axe_violations(page, ["color-contrast"])
        finally:
            browser.close()
