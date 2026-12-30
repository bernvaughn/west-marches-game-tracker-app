"""Browser tests: ensure toast is hidden when a modal (buy sheet) opens.

The toast "Bought X from Y" stays for 5 seconds, but if a modal opens
immediately after a purchase, the toast should be hidden before it covers
the Cancel/Buy buttons of the buy sheet.
"""

import pytest
from playwright.sync_api import sync_playwright

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopStock
from shops.seeding import seed_default_general_store
from tests.browser import new_page, session_cookie


def _make_shop_with_two_items():
    """Seed a club, character with coins, and a shop with two items in stock."""
    club = Club.objects.create(name="Demo", slug="demo")
    user = User.objects.create_user("alice@example.com", password="demo-password")
    Membership.objects.create(user=user, club=club)
    membership = Membership.objects.get(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Aria")

    # Give character coins to buy items
    record(character, "award", [Line(coins=10000)])

    # Item 1
    item_a = Item.objects.create(club=club, name="Rope", value_cp=50)
    # Item 2
    item_b = Item.objects.create(club=club, name="Torch", value_cp=50)

    # Seed the shop with both items in stock
    seed_default_general_store(club)
    shop = Shop.objects.get(club=club, name="General Store")
    stock_a, _ = ShopStock.objects.get_or_create(
        shop=shop, item=item_a, defaults={"quantity": 5, "buy_percent": 50}
    )
    stock_b, _ = ShopStock.objects.get_or_create(
        shop=shop, item=item_b, defaults={"quantity": 5, "buy_percent": 50}
    )

    # Make the shop open
    Rotation.objects.create(
        club=club, name="Always open", open_date="2000-01-01", close_date="2099-12-31"
    ).shops.add(shop)

    return club, user, shop, character, item_a, item_b, stock_a, stock_b


def _buy(page, stock_id):
    """Click Buy on a stock item, submit the buy sheet, wait for modal to close."""
    page.locator(f'[data-wm-focus-key="stock-{stock_id}"]:visible').first.click()
    page.wait_for_selector("#app-modal .modal-content form", state="visible")
    page.locator('#app-modal button[type="submit"]').first.click()
    page.wait_for_selector(".wm-toast .wm-toast-message", timeout=5000)
    page.wait_for_function("() => !document.getElementById('app-modal').classList.contains('show')")


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U962")
@pytest.mark.parametrize("viewport", [{"width": 375, "height": 667}])
def test_toast_clears_for_buy_sheet(viewport, live_server):
    """At 375 x 667, buying item A then opening item B's buy sheet
    should not cover buttons with toast."""
    club, user, shop, character, item_a, item_b, stock_a, stock_b = _make_shop_with_two_items()

    session_id = session_cookie(user)

    with sync_playwright() as pw:
        browser, page = new_page(
            pw, live_server, session_id, width=viewport["width"], height=viewport["height"]
        )
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/?view=table")
            page.wait_for_load_state("networkidle")

            # ---- Buy item A in place (toast appears, modal closes) ----
            _buy(page, stock_a.id)

            # Toast should be visible now
            page.wait_for_function(
                "() => document.querySelectorAll('.wm-toast').length > 0",
                timeout=3000,
            )

            # ---- Open item B's buy sheet (modal opens) ----
            # Click Buy on item B
            buy_b_locator = page.locator(f'[data-wm-focus-key="stock-{stock_b.id}"]:visible').first
            assert buy_b_locator.count() == 1, "Buy button for item B not found"
            buy_b_locator.click()

            # Wait for buy sheet modal to appear
            page.wait_for_selector("#app-modal .modal-content form", state="visible")

            # Wait for toast to be fully removed (fix hides it then removes after 200ms)
            page.wait_for_function(
                "() => document.querySelectorAll('.wm-toast').length === 0",
                timeout=2000,
            )

            # Verify Cancel and Buy buttons are visible in the modal footer
            cancel_btn = page.locator(
                '#app-modal button.btn-outline-secondary[data-bs-dismiss="modal"]'
            )
            buy_btn = page.locator('#app-modal button.btn-primary[type="submit"]')
            assert cancel_btn.is_visible(), "Cancel button should be fully visible"
            assert buy_btn.is_visible(), "Buy button should be fully visible"

            # Verify buttons are not covered by toast using elementFromPoint
            cancel_box = cancel_btn.bounding_box()
            buy_box = buy_btn.bounding_box()
            assert cancel_box, "Cancel button bounding box not found"
            assert buy_box, "Buy button bounding box not found"

            # Check corners and center of each button - no toast should be at those points
            for box in [cancel_box, buy_box]:
                for x, y in [
                    (box["x"], box["y"]),  # top-left
                    (box["x"] + box["width"], box["y"]),  # top-right
                    (box["x"], box["y"] + box["height"]),  # bottom-left
                    (box["x"] + box["width"], box["y"] + box["height"]),  # bottom-right
                    (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2),  # center
                ]:
                    # Check in one evaluate call: element at point should not be inside a toast
                    is_toast = page.evaluate(
                        "({x, y}) => {"
                        "  const el = document.elementFromPoint(x, y);"
                        "  return el !== null && el.closest('.wm-toast') !== null;"
                        "}",
                        {"x": x, "y": y},
                    )
                    assert not is_toast, f"Toast covers button at ({x}, {y})"

        finally:
            browser.close()
