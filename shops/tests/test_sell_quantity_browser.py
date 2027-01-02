import pytest

from items.services import StackedPricingService
from ledger.services import available_coins, available_items
from ledger.templatetags.coins import coins
from ledger.tests.helpers import coin_plain
from shops.selling import sale_total
from shops.tests.test_sell_button_browser import _make_shop_with_loot
from tests.browser import context_page, session_cookie


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U2522")
@pytest.mark.parametrize("stacked", [False, True])
def test_sell_typed_quantity(live_server, stacked):
    from playwright.sync_api import expect, sync_playwright

    club, user, shop, character, item = _make_shop_with_loot()
    if stacked:
        item.is_stacked = True
        item.unit_name = "ft"
        item.value_units = 10
        item.save()
    total = sale_total(shop, item, 3)
    units = StackedPricingService.unit_label(item, 3)
    cookie = session_cookie(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, cookie, width=375)
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.locator('.wm-inventory-sell a[aria-label="Sell Rope"]').first.click()
            modal = page.locator("#app-modal")
            quantity = modal.get_by_label("Quantity")
            submit = modal.get_by_role("button", name="Sell as Aria")
            quantity.fill("3")
            expect(modal.locator("#sell-summary")).to_contain_text(units, timeout=3000)
            for invalid in ("", "0", "4"):
                with page.expect_response(lambda response: "/sell/" in response.url):
                    quantity.fill(invalid)
                expect(modal.locator("#sell-summary [role=alert].error")).to_be_visible()
                expect(submit).to_be_disabled()
            quantity.fill("3")
            expect(modal.locator("#sell-summary")).to_contain_text(units, timeout=3000)
            expect(modal.locator("dt", has_text="Total")).to_have_count(1)
            for label in ("Total", "Coins after"):
                amount = modal.locator("dt", has_text=label).locator("+ dd")
                assert coin_plain(amount.inner_html()) == coin_plain(coins(total))
            submit.click()
            expect(modal).to_be_hidden()
        finally:
            browser.close()
    assert available_items(character).get(item.pk, 0) == 0
    assert available_coins(character) == total
