"""Browser test: a first sale from the dashboard, then a purchase, on a phone.

Run with ``-m browser``.
"""

import pytest

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, coin_balance, item_quantities, record
from player_characters.models import Character, JunkMark
from shops.tests.test_shop_buy_button_browser import _session_id

MAX_TAPS = 5


def _setup():
    club = Club.objects.create(name="Demo", slug="demo")
    seller_user = User.objects.create_user("seller@example.com", password="demo-password")
    buyer_user = User.objects.create_user("buyer@example.com", password="demo-password")
    seller_member = Membership.objects.create(user=seller_user, club=club)
    buyer_member = Membership.objects.create(user=buyer_user, club=club)
    seller = Character.objects.create(club=club, owner=seller_member, name="Borin")
    buyer = Character.objects.create(club=club, owner=buyer_member, name="Aria")
    item = Item.objects.create(club=club, name="Rope", value_cp=3000)
    record(seller, "award", [Line(item=item, quantity=1)])
    record(buyer, "award", [Line(coins=100000)])
    return club, seller_user, buyer_user, seller, buyer, item


class _Taps:
    """Count every tap the seller makes."""

    def __init__(self):
        self.count = 0

    def click(self, locator):
        self.count += 1
        locator.click()


def _phone_page(pw, live_server, session_id):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 390, "height": 844})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    return browser, context.new_page()


def _list_item(live_server, session_id, club, item):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _phone_page(pw, live_server, session_id)
        try:
            taps = _Taps()
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            page.wait_for_load_state("networkidle")
            taps.click(page.locator('a[href$="/characters/mine/"]:visible').first)
            page.wait_for_load_state("networkidle")
            taps.click(page.locator("#sheet-tab-inventory"))
            page.wait_for_selector("#stall-explainer")
            assert "Your stall:" in page.locator("#stall-explainer").inner_text()
            row = page.locator(f"#inventory-row-{item.pk}")
            taps.click(row.locator(".wm-row-menu-toggle"))
            taps.click(row.get_by_text("Sell to other players"))
            page.wait_for_selector("#app-modal .modal-dialog > .modal-content form")
            assert "Your stall is your own small shop" in page.locator("#app-modal").inner_text()
            taps.click(page.locator("#app-modal").get_by_role("button", name="Put up for sale"))
            page.wait_for_selector("#app-modal.show", state="detached", timeout=10000)
            return taps.count
        finally:
            browser.close()


def _buy_from_town(live_server, session_id, club):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _phone_page(pw, live_server, session_id)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/shops/")
            page.wait_for_load_state("networkidle")
            page.locator("#town-stalls").get_by_role("link", name="Borin's stall").click()
            page.wait_for_load_state("networkidle")
            page.locator(".wm-stall-card-buy a[data-app-modal]").first.click()
            page.wait_for_selector("#app-modal.show .wm-qty-stepper")
            page.locator("#app-modal").get_by_role("button", name="Buy as Aria").click()
            page.wait_for_timeout(1500)
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U1539")
def test_first_sale_from_dashboard_then_buy(live_server):
    club, seller_user, buyer_user, seller, buyer, item = _setup()
    seller_before = coin_balance(seller)
    taps = _list_item(live_server, _session_id(seller_user), club, item)
    assert taps <= MAX_TAPS, taps
    seller.refresh_from_db()
    assert seller.shop_open
    assert JunkMark.objects.get(character=seller, item=item).quantity == 1

    _buy_from_town(live_server, _session_id(buyer_user), club)
    assert item_quantities(buyer).get(item.pk) == 1
    assert coin_balance(seller) - seller_before == 3000
    assert coin_balance(buyer) == 100000 - 3000
