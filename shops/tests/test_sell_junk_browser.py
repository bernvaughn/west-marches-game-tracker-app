"""Browser regression test: 'Sell ticked items' with nothing ticked shows an error.

The shop Sell junk modal must show a red "Tick at least one item." alert when
the submit is clicked with no row ticked, instead of silently doing nothing.
Covers /c/<club>/shops/<id>/ at 1280 and 390 px.
"""

import re

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, available_coins, record
from player_characters.junk import set_junk
from player_characters.models import Character
from shops.models import Rotation, Shop


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _seed(club: Club):
    """One character with a junk item and one shop that is always open."""
    user = User.objects.create_user("alice@example.com", password="demo-password")
    Membership.objects.create(user=user, club=club)
    membership = Membership.objects.get(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Aria")
    item = Item.objects.create(club=club, name="Parchment", value_cp=10)
    record(character, "award", [Line(item=item, quantity=3)])
    set_junk(character, item, 3, user)
    shop = Shop.objects.create(
        club=club, name="General Store", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(
        club=club, name="Always open", open_date="2000-01-01", close_date="2099-12-31"
    ).shops.add(shop)
    return user, shop, character, item


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize("width", [1280, 390])
def test_sell_junk_nothing_ticked_shows_error(live_server, club, width):
    """Submit the shop Sell junk modal with no row ticked: visible error."""
    user, shop, character, item = _seed(club)
    session_id = _session_id(user)
    before_coins = available_coins(character)

    console_errors = []
    error_statuses = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.on(
                "console",
                lambda m: console_errors.append(m.text) if m.type == "error" else None,
            )
            page.on(
                "response",
                lambda r: error_statuses.append(r.status) if r.status >= 400 else None,
            )
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # Open the Sell junk modal from Your inventory.
            page.locator('a:has-text("Sell junk")').first.click()
            expect(page.locator("#app-modal .modal-content")).to_be_visible(timeout=5000)

            # Every row is ticked by default: untick them all.
            boxes = page.locator('#app-modal input[name="item"][type="checkbox"]')
            assert boxes.count() >= 1, "Expected at least one junk row in the modal"
            for i in range(boxes.count()):
                box = boxes.nth(i)
                if box.is_checked():
                    box.uncheck()

            # Wait for the live total to follow the ticks.
            expect(page.locator("#junk-total")).to_have_text(re.compile(r"0 cp"), timeout=5000)

            # Click "Sell ticked items" with nothing ticked.
            page.locator('#app-modal button[type="submit"]:has-text("Sell ticked items")').click()

            # The modal reloads with a red alert instead of selling anything.
            alert = page.locator("#app-modal [role=alert]")
            expect(alert).to_be_visible(timeout=5000)
            expect(alert).to_have_text("Tick at least one item.")

            assert not error_statuses, error_statuses
            assert not console_errors, console_errors
        finally:
            browser.close()

    # Nothing was sold: coins are unchanged.
    assert available_coins(character) == before_coins


def _open(pw, live_server, session_id, width):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    return browser, context.new_page()


@pytest.mark.story("U963")
@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize("width", [1280, 390])
def test_sell_junk_on_shop_page_keeps_place(live_server, club, width):
    user, shop, character, item = _seed(club)
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, width)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")
            page.evaluate("document.body.dataset.marker = 'kept'")
            page.locator('#your-inventory a:has-text("Sell junk")').click()
            expect(page.locator("#app-modal .modal-content")).to_be_visible(timeout=5000)
            page.locator('#app-modal button[type="submit"]:has-text("Sell ticked items")').click()
            expect(page.locator(".wm-toast-success .wm-toast-message").first).to_contain_text(
                "Sold junk to General Store"
            )
            expect(page.locator("#your-inventory")).to_contain_text(
                "1 spsilver pieces 5 cpcopper pieces", timeout=5000
            )
            expect(page.locator("#your-inventory a:has-text('Sell junk')")).to_have_count(0)
            assert page.evaluate("document.body.dataset.marker") == "kept"
            expect(page.locator("#app-modal")).not_to_be_visible()
            expect(page.locator("#your-inventory-title")).to_be_focused()
        finally:
            browser.close()


@pytest.mark.story("U963")
@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize("width", [1280, 390])
def test_sell_junk_on_sheet_keeps_place(live_server, club, width):
    user, shop, character, item = _seed(club)
    session_id = _session_id(user)
    sheet = f"{live_server.url}/c/{club.slug}/characters/{character.pk}/?tab=inventory"
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, session_id, width)
        try:
            page.goto(sheet)
            page.wait_for_load_state("networkidle")
            page.evaluate("document.body.dataset.marker = 'kept'")
            page.locator('#sheet-inventory a:has-text("Sell junk")').click()
            expect(page.locator("#app-modal .modal-content")).to_be_visible(timeout=5000)
            page.locator('#app-modal button[type="submit"]:has-text("Sell ticked items")').click()
            expect(page.locator(".wm-toast-success .wm-toast-message").first).to_contain_text(
                "Sold junk to General Store"
            )
            expect(page.locator("#sheet-inventory")).not_to_contain_text("Parchment", timeout=5000)
            assert page.evaluate("document.body.dataset.marker") == "kept"
            assert page.url == sheet
            page.goto(sheet.replace("tab=inventory", "tab=overview"))
            expect(page.locator("#sheet-junk-value")).to_be_empty()
        finally:
            browser.close()
