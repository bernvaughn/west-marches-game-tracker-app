"""Browser check of the welcome card at 375 px.

Run with: uv run pytest -m browser accounts/tests/test_dashboard_welcome_browser.py
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from play_sessions.models import PlaySession
from tests.browser import new_page, session_cookie

pytestmark = pytest.mark.story("U2334")


@pytest.mark.browser
@pytest.mark.django_db
def test_welcome_card_at_375(live_server, club, player):
    PlaySession.objects.create(
        club=club, title="The Sunken Keep", starts_at=timezone.now() + timedelta(days=3)
    )
    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=375, height=800)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            card = page.locator("#welcome-card")
            expect(card).to_be_visible()
            expect(card.locator(".btn-primary")).to_have_count(1)
            expect(page.locator(".wm-plan-badge")).to_have_count(0)
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
            card.get_by_role("button", name="Yes").click()
            expect(card).to_contain_text("You: Yes")
            expect(card.get_by_role("status")).to_contain_text("Saved. You answered Yes.")
            assert page.url.endswith("/accounts/dashboard/")
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
        finally:
            browser.close()
