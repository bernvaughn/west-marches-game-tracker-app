"""Browser regression test: the Sell button opens the modal.

The sell button inside the inventory card was broken because the card's
hx-select/hx-swap/hx-target attributes were inherited by the button.
The fix adds hx-disinherit to the card. This test verifies the modal
opens and the full sell flow works.
"""

import pytest

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopStock
from shops.seeding import seed_default_general_store
from tests.browser import context_page, session_cookie

CLUB_SLUG = "demo"


def _make_shop_with_loot():
    """Seed a club, one player character with an item, and a shop that buys it."""
    club = Club.objects.create(name="Demo", slug=CLUB_SLUG)
    user = User.objects.create_user("alice@example.com", password="demo-password")
    Membership.objects.create(user=user, club=club)
    # Exactly one owned character -> auto-selected for this club.
    membership = Membership.objects.get(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Aria")

    # Give the character an item to sell.
    item = Item.objects.create(club=club, name="Rope", value_cp=50)
    record(character, "award", [Line(item=item, quantity=3)])

    # Seed the shop with that item in stock so it has a buy price.
    seed_default_general_store(club)
    shop = Shop.objects.get(club=club, name="General Store")
    ShopStock.objects.get_or_create(
        shop=shop, item=item, defaults={"quantity": 5, "buy_percent": 50}
    )

    # Make the shop open.
    Rotation.objects.create(
        club=club, name="Always open", open_date="2000-01-01", close_date="2099-12-31"
    ).shops.add(shop)

    return club, user, shop, character, item


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U239503")
def test_sell_button_opens_modal(live_server):
    """Clicking the Sell icon opens the modal (does not get swallowed by hx-select)."""
    club, user, shop, character, item = _make_shop_with_loot()
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, session_id, width=375)
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            sell_button = page.locator(
                'table.wm-inventory-sell tr:has-text("Rope") td.actions a[aria-label="Sell Rope"]'
            ).first

            assert sell_button.count() == 1, "Sell button for Rope not found in inventory table"
            details = page.locator('.wm-inventory-sell [aria-label="Details for Rope"]').first
            for control in (details, sell_button):
                control.evaluate("el => el.scrollIntoView({block: 'center', behavior: 'instant'})")
                box = control.bounding_box()
                assert box["width"] >= 44 and box["height"] >= 44
                assert control.evaluate("""el => {
                    const rect = el.getBoundingClientRect();
                    const x = rect.x + rect.width / 2;
                    const y = rect.y + rect.height / 2;
                    return [[0, -21], [0, 21], [-21, 0], [21, 0]].every(([dx, dy]) =>
                        el.contains(document.elementFromPoint(x + dx, y + dy)));
                }""")
            sell_button.click()

            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="visible", timeout=3000
            )

            modal = page.locator("#app-modal")
            page.wait_for_function(
                "() => document.getElementById('app-modal').classList.contains('show')",
                timeout=3000,
            )
            has_show = modal.evaluate("el => el.classList.contains('show')")
            assert has_show, "Modal should have 'show' class"

            modal_content = page.locator("#app-modal .modal-content")
            assert modal_content.is_visible(), "Modal content should be visible"
            content_html = modal_content.inner_html()
            assert "Sell" in content_html, "Modal should contain sell form"
            assert "Rope" in content_html, "Modal should mention the item name"
            assert 'name="quantity"' in content_html, "Modal should have quantity input"

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
def test_sell_flow_confirms_and_refreshes_inventory(live_server):
    """Full sell flow: open modal, sell, inventory refreshes."""
    club, user, shop, character, item = _make_shop_with_loot()
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, session_id)
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # Click the Sell button for Rope in the inventory table.
            sell_button = page.locator(
                'table.wm-inventory-sell tr:has-text("Rope") td.actions a[aria-label="Sell Rope"]'
            ).first
            assert sell_button.count() == 1, "Sell button for Rope not found in inventory table"
            sell_button.click()

            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="visible", timeout=3000
            )

            # The sell form has confirmed=1, so clicking "Sell as" sells immediately.
            sell_submit = page.locator('#app-modal button[type="submit"]:has-text("Sell as")').first
            assert sell_submit.count() == 1, "Sell submit button not found"
            sell_submit.click()

            page.wait_for_function(
                "() => !document.getElementById('app-modal').classList.contains('show')",
                timeout=3000,
            )

            # The inventory Qty cell for Rope should go from 3 to 2.
            # td.num cells in order: base value, weight, qty, sells for
            page.wait_for_function(
                """() => {
                    const rows = document.querySelectorAll('table.wm-inventory-sell tr');
                    for (const row of rows) {
                        if (row.textContent.includes('Rope')) {
                            const cells = row.querySelectorAll('td.num');
                            if (cells.length >= 3 && cells[2].textContent.trim() === '2') {
                                return true;
                            }
                        }
                    }
                    return false;
                }""",
                timeout=3000,
            )
            row = page.locator('table.wm-inventory-sell tr:has-text("Rope")').first
            qty_cell = row.locator("td.num").nth(2)
            assert qty_cell.text_content().strip() == "2", (
                "Inventory Qty should be 2 after selling 1"
            )

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
def test_sell_shows_success_toast_and_no_stale_alert(live_server):
    """Selling an item shows a success toast right away, and no stale alert after reload."""
    club, user, shop, character, item = _make_shop_with_loot()
    session_id = session_cookie(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = context_page(browser, live_server, session_id)
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # Click the Sell button for Rope in the inventory table.
            sell_button = page.locator(
                'table.wm-inventory-sell tr:has-text("Rope") td.actions a[aria-label="Sell Rope"]'
            ).first
            assert sell_button.count() == 1, "Sell button for Rope not found in inventory table"
            sell_button.click()

            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="visible", timeout=3000
            )

            # The sell form has confirmed=1, so clicking "Sell as" sells immediately.
            sell_submit = page.locator('#app-modal button[type="submit"]:has-text("Sell as")').first
            assert sell_submit.count() == 1, "Sell submit button not found"
            sell_submit.click()

            page.wait_for_function(
                "() => !document.getElementById('app-modal').classList.contains('show')",
                timeout=3000,
            )

            # A success toast appears right after the sell.
            page.wait_for_function(
                "() => document.querySelectorAll('.wm-toast-success').length > 0",
                timeout=3000,
            )
            toast = page.locator(".wm-toast-success .wm-toast-message").first
            assert "Sold" in toast.inner_text(), "Success toast should confirm the sale"

            # Reload: no stale alert should show the old sale message.
            page.reload()
            page.wait_for_load_state("networkidle")
            assert page.locator(".wm-alert").count() == 0, (
                "No stale alert should appear after reload"
            )

        finally:
            browser.close()
