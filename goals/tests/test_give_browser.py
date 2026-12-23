"""Browser test: giving to a club goal fills the bar with no reload.

Run with: pytest -m browser goals/tests/test_give_browser.py
"""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from ledger.services import LedgerService, Line

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U969"),
    pytest.mark.django_db(transaction=True),
]


def _cookie(player):
    client = Client()
    client.force_login(player)
    return client.cookies["sessionid"].value


def _open(pw, live_server, cookie, width, reduced=False):
    browser = pw.chromium.launch()
    kwargs = {"reduced_motion": "reduce"} if reduced else {}
    context = browser.new_context(viewport={"width": width, "height": 800}, **kwargs)
    context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
    return browser, context.new_page()


@pytest.mark.parametrize("reduced", [False, True])
@pytest.mark.parametrize("width", [390, 1280])
def test_give_fills_bar_in_place(club, player, character, make_goal, live_server, width, reduced):
    LedgerService().record(character, "award", [Line(coins=1000)], actor=player)
    goal = make_goal(club, coins=1000)
    cookie = _cookie(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, cookie, width, reduced)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/goals/{goal.pk}/")
            page.evaluate("window.__marker = 1")
            page.fill("#goal-give input[name=coins_gp]", "2")
            page.locator("#goal-give button[type=submit]").click()
            expect(page.get_by_text("gave 2 gp")).to_be_visible()
            expect(page.locator("#goal-progress progress")).to_have_attribute("value", "20")
            expect(page.locator("#goal-give-title")).to_be_focused()
            assert page.evaluate("window.__marker") == 1
            if reduced:
                assert page.locator(".wm-goal-fill").count() == 0
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


def test_give_error_shows_in_card(club, player, character, make_goal, live_server):
    LedgerService().record(character, "award", [Line(coins=100)], actor=player)
    goal = make_goal(club, coins=1000)
    cookie = _cookie(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, cookie, 390)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/goals/{goal.pk}/")
            page.fill("#goal-give input[name=coins_gp]", "2")
            page.locator("#goal-give button[type=submit]").click()
            expect(page.locator("#goal-give .goal-give-error")).to_be_visible()
        finally:
            browser.close()
