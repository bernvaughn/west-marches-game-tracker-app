"""Browser test: marking interest in a rumour changes only its row.

Run with: pytest -m browser play_sessions/tests/test_rumour_interest_browser.py
"""

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from play_sessions.models import Rumour

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U968"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.parametrize("width", [390, 1280])
def test_interest_in_place(club, player, live_server, width):
    rumour = Rumour.objects.create(club=club, text="Lights in the old mill")
    client = Client()
    client.force_login(player)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + reverse("play_sessions:rumour_board", args=[club.slug]))
            page.evaluate("window.__marker = 1")
            button = page.locator(f"#rumour-{rumour.pk} button[data-wm-focus-key]")
            button.click()
            expect(button).to_have_attribute("aria-pressed", "true")
            expect(button).to_be_focused()
            assert page.evaluate("window.__marker") == 1
            expect(page.get_by_text("You are interested in")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            button.click()
            expect(button).to_have_attribute("aria-pressed", "false")
            expect(page.get_by_text("You are no longer interested in")).to_be_visible()
        finally:
            browser.close()
