"""Browser test: the shop page hides what the shop will not buy (U320) at 390 and 1280."""

import pytest
from playwright.sync_api import expect, sync_playwright

from items.models import Item
from shops.models import Shop, ShopBuyEntry
from shops.tests.test_sell_junk_browser import _seed, _session_id


@pytest.mark.story("U320")
@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize("width", [1280, 390])
def test_shop_page_hides_refused_items(live_server, club, width):
    user, shop, character, item = _seed(club)
    from ledger.services import Line, record
    from player_characters.junk import set_junk

    gem = Item.objects.create(club=club, name="Gemstone", value_cp=300)
    record(character, "award", [Line(item=gem, quantity=1)])
    set_junk(character, gem, 1, user)
    shop.buy_mode = Shop.BuyMode.WHITELIST
    shop.save()
    ShopBuyEntry.objects.create(shop=shop, item=item)
    session_id = _session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")
            card = page.locator("#your-inventory")
            expect(card.locator(".wm-inv-hidden")).to_be_visible()
            expect(card).not_to_contain_text("Gemstone")
            page.locator('a:has-text("Sell junk")').first.click()
            modal = page.locator("#app-modal .modal-content")
            expect(modal).to_contain_text("1 junk item this shop won't buy is left out.")
            assert modal.locator('input[name="item"]').count() == 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                "page overflows horizontally"
            )
        finally:
            browser.close()


@pytest.mark.story("U320")
@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.parametrize("width", [1280, 390])
def test_sell_junk_picker_lists_buyers_only(live_server, club, width):
    from ledger.services import Line, record
    from player_characters.junk import set_junk
    from shops.models import Rotation

    user, shop, character, item = _seed(club)
    gem = Item.objects.create(club=club, name="Gemstone", value_cp=300)
    record(character, "award", [Line(item=gem, quantity=1)])
    set_junk(character, gem, 1, user)
    picky = Shop.objects.create(
        club=club, name="Picky Shop", sell_percent=100, buy_percent=50, buy_mode="whitelist"
    )
    ShopBuyEntry.objects.create(shop=picky, item=item)
    Rotation.objects.get(club=club).shops.add(picky)
    session_id = _session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/sell-junk-pick/")
            page.wait_for_load_state("networkidle")
            expect(page.locator(".wm-shop-picker")).to_contain_text("Won't buy: Gemstone")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                "page overflows horizontally"
            )
        finally:
            browser.close()
