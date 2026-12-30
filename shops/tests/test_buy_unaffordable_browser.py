"""Browser check: lowering the quantity enables the Buy button without a reload."""

import pytest

from items.models import Item
from ledger.services import Line, record
from shops.models import Rotation, ShopStock
from shops.tests.test_shop_buy_button_browser import _make_shop
from shops.tests.test_stall_buy_sheet_browser import _make_stall, _open_sheet
from tests.browser import context_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U2402")]


def test_stall_buy_button_follows_quantity(live_server):
    from playwright.sync_api import sync_playwright

    club, user, seller = _make_stall(100)
    session_id = session_cookie(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, session_id, width=375, height=812)
            _open_sheet(page, live_server, club, seller)
            page.locator('#app-modal [data-wm-step="1"]').click()
            page.wait_for_selector("#buy-short:not([hidden])")
            assert page.locator("#buy-submit").is_disabled()
            page.locator('#app-modal [data-wm-step="-1"]').click()
            page.wait_for_selector("#buy-short[hidden]", state="attached")
            assert page.locator("#buy-submit").is_enabled()
            page.context.close()
        finally:
            browser.close()


def test_shop_buy_button_follows_quantity(live_server):
    from playwright.sync_api import sync_playwright

    from player_characters.models import Character

    club, user, shop = _make_shop()
    character = Character.objects.get(club=club)
    item = Item.objects.create(club=club, name="Gold Statue", value_cp=1000)
    ShopStock.objects.create(shop=shop, item=item, quantity=5, buy_percent=100)
    Rotation.objects.create(
        club=club, name="Always open", open_date="2000-01-01", close_date="2099-12-31"
    ).shops.add(shop)
    record(character, "award", [Line(coins=1500)])
    session_id = session_cookie(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, session_id, width=375, height=812)
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/?view=table")
            page.wait_for_load_state("networkidle")
            page.locator("tr", has_text="Gold Statue").locator("td.actions a.btn").click()
            page.wait_for_selector("#app-modal #buy-submit")
            assert page.locator("#buy-submit").is_enabled()
            page.locator('#app-modal [data-wm-step="1"]').click()
            page.wait_for_selector("#buy-short:not([hidden])")
            assert page.locator("#buy-submit").is_disabled()
            page.locator('#app-modal [data-wm-step="-1"]').click()
            page.wait_for_selector("#buy-short[hidden]", state="attached")
            assert page.locator("#buy-submit").is_enabled()
            page.context.close()
        finally:
            browser.close()
