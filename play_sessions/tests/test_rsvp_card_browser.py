"""Browser test: an RSVP answer on the dashboard card changes it with no reload.

Run with: pytest -m browser play_sessions/tests/test_rsvp_card_browser.py
"""

from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership
from play_sessions.models import PlaySession
from player_characters.models import Character

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U966"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.parametrize("width", [390, 1280])
def test_card_answer_in_place(club, player, live_server, width):
    member = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=member, name="Aria")
    session = PlaySession.objects.create(
        club=club, title="Raid", starts_at=timezone.now() + timedelta(days=2)
    )

    client = Client()
    client.force_login(player)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/")
            page.evaluate("window.__marker = 1")
            maybe = page.locator(f"#coming-up-rsvp-{session.pk} button[value=maybe]")
            maybe.click()
            maybe = page.locator(f"#coming-up-rsvp-{session.pk} button[value=maybe]")
            expect(maybe).to_have_attribute("aria-pressed", "true")
            expect(maybe).to_be_focused()
            assert page.evaluate("window.__marker") == 1
            expect(
                page.get_by_text("Your RSVP is saved. You got 1 downtime point.")
            ).to_be_visible()
            expect(
                page.locator(
                    "#dashboard-card-header .wm-dashboard-stat", has_text="Downtime Points"
                )
            ).to_contain_text("1")
            expect(page.locator("#dashboard-card-ready")).to_contain_text("You said Maybe")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
