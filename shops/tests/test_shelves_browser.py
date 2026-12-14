"""Browser coverage for the default shop layout and remembered view choice."""

import pytest
from django.urls import reverse


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U255")
@pytest.mark.story("U256")
def test_shop_defaults_to_shelves_at_390px(
    live_server, login, rich_character, club, shop, always_open, stock
):
    from playwright.sync_api import expect, sync_playwright

    client = login(rich_character.owner.user)
    url = live_server.url + reverse("shops:detail", args=[club.slug, shop.id])

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
            )
            page = context.new_page()
            page.goto(url)
            shelf_item = page.locator("#stock .wm-shelf-item")
            table = page.locator("#stock .wm-shop-stock")
            expect(shelf_item).to_be_visible()
            expect(table).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth") <= 390

            shelf_item.click()
            expect(page.locator("#app-modal").get_by_text("Buy Rope", exact=True)).to_be_visible()
            page.keyboard.press("Escape")
            expect(page.locator("#app-modal")).to_be_hidden()

            page.get_by_role("button", name="Show table").click()
            expect(table).to_be_visible()
            page.reload()
            expect(table).to_be_visible()
            page.goto(url)
            expect(table).to_be_visible()

            page.get_by_role("button", name="Show shelves").click()
            expect(shelf_item).to_be_visible()
            page.goto(url)
            expect(shelf_item).to_be_visible()
        finally:
            browser.close()
