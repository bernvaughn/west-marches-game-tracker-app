"""Browser tests: after a buy, the shop updates in place and focus returns (U962)."""

import pytest

from ledger.services import Line, coin_balance, record
from shops.models import ShopStock
from shops.tests.test_sell_button_browser import _make_shop_with_loot, _session_id

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U962")]
VIEWPORTS = [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]


def _buy(page, stock_id):
    page.locator(f'[data-wm-focus-key="stock-{stock_id}"]:visible').first.click()
    page.wait_for_selector("#app-modal .modal-content form", state="visible")
    page.locator('#app-modal button[type="submit"]').first.click()
    page.wait_for_selector(".wm-toast .wm-toast-message", timeout=5000)
    page.wait_for_function("() => !document.getElementById('app-modal').classList.contains('show')")


def _open(pw, live_server, viewport, session_id, path):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport=viewport)
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(f"{live_server.url}{path}")
    page.wait_for_load_state("networkidle")
    return browser, page


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_buy_one_of_several_keeps_page_and_focus(viewport, live_server):
    club, user, shop, character, item = _make_shop_with_loot()
    stock = ShopStock.objects.get(shop=shop, item=item)
    ShopStock.objects.filter(pk=stock.pk).update(quantity=5)
    from shops.services import sell_price

    stock.refresh_from_db()
    price = sell_price(stock)
    record(character, "award", [Line(coins=price - coin_balance(character) % price + price)])

    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, viewport, session_id, f"/c/{club.slug}/shops/{shop.id}/?view=table"
        )
        try:
            page.evaluate("document.body.dataset.keepPlace = '1'")
            balance_before = page.locator(".wm-shop-balance").inner_text()
            _buy(page, stock.id)
            assert "Bought" in page.locator(".wm-toast .wm-toast-message").first.inner_text()
            page.wait_for_function(
                "(b) => document.querySelector('.wm-shop-balance').innerText !== b",
                arg=balance_before,
            )
            assert page.evaluate("document.body.dataset.keepPlace") == "1", "page reloaded"
            page.wait_for_function(
                "(k) => document.activeElement?.getAttribute('data-wm-focus-key') === k",
                arg=f"stock-{stock.id}",
            )
        finally:
            browser.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_buy_last_unit_focuses_stock_heading(viewport, live_server):
    club, user, shop, character, item = _make_shop_with_loot()
    other = ShopStock.objects.get(shop=shop, item=item)
    ShopStock.objects.filter(pk=other.pk).update(quantity=1)
    record(character, "award", [Line(coins=100000)])

    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = _open(
            pw, live_server, viewport, session_id, f"/c/{club.slug}/shops/{shop.id}/?view=table"
        )
        try:
            _buy(page, other.id)
            page.wait_for_function("() => document.activeElement?.id === 'shop-stock-heading'")
        finally:
            browser.close()
