"""Browser test: buying in a shop keeps the page in place (U928)."""

import pytest

from ledger.services import Line, record
from shops.tests.test_sell_button_browser import _make_shop_with_loot, _session_id


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U928")
def test_buy_keeps_scroll_and_shows_toast(live_server):
    club, user, shop, character, item = _make_shop_with_loot()
    record(character, "award", [Line(coins=100000)])
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            buy = page.locator('a[hx-get*="/buy/"]:visible').first
            assert buy.count() == 1
            buy.scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, 40)")
            before = page.evaluate("window.scrollY")
            marker = page.evaluate("document.body.dataset.keepPlace = '1'; 1")
            assert marker == 1
            buy.click()
            page.wait_for_selector("#app-modal .modal-content form", state="visible")
            page.locator('#app-modal button[type="submit"]').first.click()

            page.wait_for_selector(".wm-toast .wm-toast-message", timeout=5000)
            assert "Bought" in page.locator(".wm-toast .wm-toast-message").first.inner_text()
            page.wait_for_function(
                "() => !document.getElementById('app-modal').classList.contains('show')"
            )
            assert page.evaluate("document.body.dataset.keepPlace") == "1", "page reloaded"
            assert abs(page.evaluate("window.scrollY") - before) <= 2
        finally:
            browser.close()
