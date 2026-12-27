"""Check the starting gear reveal in a real browser: cards, move-on, reduced motion, 15 items."""

import pytest

from items.models import Item
from player_characters.tests.characters.test_starting_reveal import (
    detail_url,
    grant_starting_equipment,
    reveal_url,
)

pytestmark = [pytest.mark.story("U976"), pytest.mark.browser]


def open_reveal(pw, live_server, session_id, path, width, reduced=False):
    browser = pw.chromium.launch()
    context = browser.new_context(
        viewport={"width": width, "height": 844},
        reduced_motion="reduce" if reduced else "no-preference",
    )
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + path)
    page.evaluate("document.fonts.ready")
    return browser, page


def make_items(club, count):
    return [
        (Item.objects.create(club=club, name=f"Gear {n:02d}", value_cp=10), 1) for n in range(count)
    ]


@pytest.mark.parametrize("width", [390, 1280])
def test_cards_pop_in_then_page_moves_on(
    width, transactional_db, live_server, player, login, club, character
):
    from playwright.sync_api import expect, sync_playwright

    grant_starting_equipment(character, player, make_items(club, 2), coins_cp=1500)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = open_reveal(pw, live_server, session_id, reveal_url(club, character), width)
        try:
            expect(page.locator("[data-wm-starting-reveal] .wm-reward-card")).to_have_count(3)
            replay = page.locator("[data-wm-fanfare-replay]")
            expect(replay).to_have_text("Replay")
            live = page.locator("[data-wm-live]")
            expect(live).to_contain_text("You received: +1 Gear 00, +1 Gear 01.")
            expect(live).to_contain_text("Starting coins: 15 gp.")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.wait_for_url("**" + detail_url(club, character), timeout=8000)
        finally:
            browser.close()


@pytest.mark.parametrize("width", [390, 1280])
def test_no_vibrate_console_error_on_load_without_tap(
    width, transactional_db, live_server, player, login, club, character
):
    """Loading the reveal with no tap must not log a blocked navigator.vibrate error.

    Playwright's evaluate, locators and wait_for calls grant user activation,
    so this test only uses goto and wait_for_timeout until the fanfare settles.
    """
    from playwright.sync_api import sync_playwright

    grant_starting_equipment(character, player, make_items(club, 3), coins_cp=1500)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": 844},
            reduced_motion="no-preference",
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        errors = []

        def collect(message):
            if message.type == "error":
                errors.append(message.text)

        page.on("console", collect)
        page.goto(live_server.url + reveal_url(club, character))
        page.wait_for_timeout(4000)
        vibrate_errors = [error for error in errors if error and "navigator.vibrate" in error]
        assert vibrate_errors == []
        browser.close()


def test_reduced_motion_shows_everything_and_stays(
    transactional_db, live_server, player, login, club, character
):
    from playwright.sync_api import expect, sync_playwright

    grant_starting_equipment(character, player, make_items(club, 3), coins_cp=1500)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = open_reveal(
            pw, live_server, session_id, reveal_url(club, character), 390, reduced=True
        )
        try:
            cards = page.locator("[data-wm-starting-reveal] .wm-reward-card")
            expect(cards).to_have_count(4)
            for index in range(4):
                expect(cards.nth(index)).to_be_visible()
            expect(page.locator("[data-wm-coins-text]")).to_contain_text("15 gp")
            page.wait_for_timeout(4000)
            assert page.url.endswith(reveal_url(club, character))
        finally:
            browser.close()


def test_fifteen_items_fit_on_a_phone_with_buttons_in_reach(
    transactional_db, live_server, player, login, club, character
):
    from playwright.sync_api import expect, sync_playwright

    grant_starting_equipment(character, player, make_items(club, 15), coins_cp=1500)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser, page = open_reveal(
            pw, live_server, session_id, reveal_url(club, character), 390, reduced=True
        )
        try:
            expect(page.locator("[data-wm-starting-reveal] .wm-reward-card")).to_have_count(16)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            for locator in (
                page.locator("[data-wm-skip]"),
                page.locator(".wm-reveal-actions a.btn-primary"),
            ):
                box = locator.bounding_box()
                assert 0 <= box["y"] and box["y"] + box["height"] <= 844
        finally:
            browser.close()
