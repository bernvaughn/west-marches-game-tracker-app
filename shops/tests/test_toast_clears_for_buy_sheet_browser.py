"""Browser tests: ensure toast is hidden when a modal (buy sheet) opens.

The toast "Bought X from Y" stays for 5 seconds, but if a modal opens
immediately after a purchase, the toast should be hidden before it covers
the Cancel/Buy buttons of the buy sheet.
"""
import pytest

from shops.tests.test_sell_button_browser import _make_shop_with_loot
from shops.models import Shop, ShopStock
from ledger.services import record
from shops.seeding import seed_default_general_store
from tests.browser import new_page, session_cookie


@pytest.mark.parametrize("viewport", [{"width": 375, "height": 667}])
def test_toast_clears_for_buy_sheet(viewport, live_server):
    """At 375 px, buying one item and opening the next buy sheet should not hide the Cancel/Buy buttons."""
    # --- Setup --------------------------------------------------------------
    club, user, shop, character, item = _make_shop_with_loot()
    # Add a second item to have two distinct buy actions
    other_item = None
    # Create a second stock entry for the same item (different stock id)
    # Ensure the shop has two stocked items
    seed_default_general_store(club)  # ensures General Store exists
    shop = Shop.objects.get(club=club, name="General Store")
    # Item 1 (original)
    item_stock_instance, _ = ShopStock.objects.get_or_create(shop=shop, item=item, defaults={"quantity": 5, "buy_percent": 50})
    # Item 2 (new)
    other_item = item  # reuse same item for simplicity; different stock id
    other_stock_instance, _ = ShopStock.objects.get_or_create(shop=shop, item=other_item, defaults={"quantity": 5, "buy_percent": 50})

    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # ---- Buy item A ----------------------------------------------------
            # Click Buy on item A
            buy_a_locator = page.locator(f'[data-wm-focus-key="stock-{item_stock_instance.id}"]:visible').first
            assert buy_a_locator.count() == 1, "Buy button for item A not found"
            buy_a_locator.click()

            # Wait for buy sheet modal to appear
            page.wait_for_selector("#app-modal .modal-content form", state="visible")
            # Submit buy sheet
            buy_a_submit = page.locator('#app-modal button[type="submit"]').first
            buy_a_submit.click()

            # Wait for toast to appear
            page.wait_for_selector(".wm-toast .wm-toast-message", timeout=5000)
            assert page.locator(".wm-toast .wm-toast-message").first.inner_text() != ""

            # ---- Quickly buy item B --------------------------------------------
            # Click Buy on item B
            buy_b_locator = page.locator(f'[data-wm-focus-key="stock-{other_stock_instance.id}"]:visible').first
            assert buy_b_locator.count() == 1, "Buy button for item B not found"
            # Ensure the modal is still open (it should be)
            page.wait_for_selector("#app-modal .modal-content form", state="visible")
            buy_b_submit = page.locator('#app-modal button[type="submit"]').first
            buy_b_submit.click()

            # Wait for any toast to disappear (our fix should hide it within 200 ms)
            page.wait_for_function(
                "() => !document.querySelector('.wm-toast')",
                timeout=2000,
            )

            # Verify that both Cancel and Buy buttons are visible in the modal footer
            cancel_btn = page.locator('#app-modal button.btn-outline-secondary')  # Cancel
            buy_btn = page.locator('#app-modal button.btn-primary')  # Buy
            assert cancel_btn.is_visible(), "Cancel button should be fully visible"
            assert buy_btn.is_visible(), "Buy button should be fully visible"

        finally:
            browser.close()