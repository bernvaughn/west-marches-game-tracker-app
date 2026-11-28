"""Browser regression test: the Sell button opens the modal.

The sell button inside the inventory card was broken because the card's
hx-select/hx-swap/hx-target attributes were inherited by the button.
The fix adds hx-disinherit to the card. This test verifies the modal
opens and the full sell flow works.
"""

import pytest
from django.test import Client

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopStock
from shops.seeding import seed_default_general_store

CLUB_SLUG = "demo"


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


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
    # Ensure the shop stocks the item (or add it if not present).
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
def test_sell_button_opens_modal(live_server):
    """Clicking the Sell icon opens the modal (does not get swallowed by hx-select)."""
    club, user, shop, character, item = _make_shop_with_loot()
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # Find the Sell button for the Rope row in the INVENTORY table
            # (wm-inventory-sell) and click it. The inventory table has class
            # 'wm-inventory-sell', the sell button has aria-label='Sell Rope'
            sell_button = page.locator(
                'table.wm-inventory-sell tr:has-text("Rope") td.actions a[aria-label="Sell Rope"]'
            ).first

            assert sell_button.count() == 1, "Sell button for Rope not found in inventory table"

            # Debug: check the sell button attributes
            btn_hx_get = sell_button.get_attribute("hx-get")
            btn_hx_target = sell_button.get_attribute("hx-target")
            btn_data_modal = sell_button.get_attribute("data-app-modal")
            btn_outer_html = sell_button.evaluate("el => el.outerHTML")
            print(f"SELL BUTTON OUTER HTML: {btn_outer_html}")
            print(
                f"SELL BUTTON: hx-get={btn_hx_get}, "
                f"hx-target={btn_hx_target}, data-app-modal={btn_data_modal}"
            )

            sell_button.click()

            # Wait a bit for HTMX to process
            page.wait_for_timeout(500)

            # The modal should now be visible with modal-content present.
            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="attached", timeout=3000
            )

            # Debug: print modal HTML
            modal_html = page.locator("#app-modal").inner_html()
            print("MODAL HTML:", modal_html[:1000])

            # Check if modal-content has content
            modal_content = page.locator("#app-modal .modal-content")
            content_html = modal_content.inner_html()
            print("MODAL CONTENT:", content_html[:500])

            # Verify modal is shown (has 'show' class or is visible).
            modal = page.locator("#app-modal")
            has_show = modal.evaluate("el => el.classList.contains('show')")
            print("MODAL HAS SHOW CLASS:", has_show)
            assert has_show, "Modal should have 'show' class"

            # Modal content should be present and contain the sell form.
            modal_content = page.locator("#app-modal .modal-content")
            assert modal_content.is_visible(), "Modal content should be visible"
            content_html = modal_content.inner_html()
            assert "Sell" in content_html, "Modal should contain sell form"
            assert "Rope" in content_html, "Modal should mention the item name"
            assert 'name="quantity"' in content_html, "Modal should have quantity input"
            # Initial modal does NOT have confirmed=1 (only confirmation modal does)
            assert 'name="confirmed"' not in content_html, (
                "Initial modal should not have confirmed hidden input"
            )

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
def test_sell_flow_confirms_and_refreshes_inventory(live_server):
    """Full sell flow: open modal, confirm sell, inventory refreshes."""
    club, user, shop, character, item = _make_shop_with_loot()
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # Click the Sell button for Rope in the inventory table.
            sell_button = page.locator(
                'table.wm-inventory-sell tr:has-text("Rope") td.actions a[aria-label="Sell Rope"]'
            ).first
            assert sell_button.count() == 1, "Sell button for Rope not found in inventory table"
            sell_button.click()

            # Wait for first modal (sell form) to appear.
            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="attached", timeout=3000
            )

            # Wait for the submit button to be ready.
            page.wait_for_selector(
                '#app-modal button[type="submit"]:has-text("Sell as")',
                state="attached",
                timeout=3000,
            )

            # Click the "Sell as Aria" submit button in the modal.
            # The modal form has a submit button with text like "Sell as Aria"
            sell_submit = page.locator('#app-modal button[type="submit"]:has-text("Sell as")').first
            assert sell_submit.count() == 1, "Sell submit button not found"

            # Debug: check form attributes
            form = page.locator("#app-modal form").first
            form_html = form.evaluate("el => el.outerHTML")
            print("FORM HTML:", form_html[:500])

            # Listen for network requests
            with page.expect_response(
                lambda r: "/sell/" in r.url and r.request.method == "POST", timeout=5000
            ) as response_info:
                sell_submit.click()
            response = response_info.value
            print(f"POST RESPONSE STATUS: {response.status}")
            print(f"POST RESPONSE HEADERS: {response.headers}")
            response_body = response.text()
            print(f"POST RESPONSE BODY: {response_body[:1000]}")

            # Wait a bit for HTMX to process
            page.wait_for_timeout(1000)

            # Debug: print modal content after click
            modal_content = page.locator("#app-modal .modal-content")
            html_after = modal_content.inner_html()
            print("MODAL AFTER CLICK:", html_after[:1000])

            # Check if HTMX request is in progress
            htx_request = page.evaluate('() => document.body.classList.contains("htmx-request")')
            print("HTMX REQUEST IN PROGRESS:", htx_request)

            # For non-junk items, a confirmation modal appears via HTMX.
            # Wait for the HTMX request to complete and the confirmation modal content to appear.
            # The confirmation modal has a warning alert with "not marked as junk" text.
            page.wait_for_selector(
                '#app-modal .modal-content .wm-alert--warning:has-text("not marked as junk")',
                state="attached",
                timeout=5000,
            )

            # The confirm modal should warn about non-junk.
            modal_content = page.locator("#app-modal .modal-content")
            confirm_html = modal_content.inner_html()
            print("CONFIRM MODAL HTML:", confirm_html[:1000])
            assert "not marked as junk" in confirm_html.lower(), (
                "Confirm modal should warn about non-junk"
            )

            # Click the confirm button (still says "Sell as Aria") on the second modal.
            confirm_button = page.locator(
                '#app-modal button[type="submit"]:has-text("Sell as")'
            ).first
            print(f"CONFIRM BUTTON COUNT: {confirm_button.count()}")
            if confirm_button.count() > 0:
                btn_html = confirm_button.evaluate("el => el.outerHTML")
                print(f"CONFIRM BUTTON HTML: {btn_html}")
            assert confirm_button.count() == 1, "Confirm button not found"

            # Listen for the second POST response (should be 204 with triggers)
            with page.expect_response(
                lambda r: "/sell/" in r.url and r.request.method == "POST", timeout=5000
            ) as response_info:
                confirm_button.click()
            response2 = response_info.value
            print(f"CONFIRM POST RESPONSE STATUS: {response2.status}")
            print(f"CONFIRM POST RESPONSE HEADERS: {response2.headers}")

            # The modal should close and the inventory card should refresh.
            # Wait for modal to close (no longer has 'show' class).
            page.wait_for_function(
                "() => !document.getElementById('app-modal').classList.contains('show')",
                timeout=3000,
            )

            # The inventory card should now show 2 Rope instead of 3.
            page.wait_for_selector('#your-inventory:has-text("2")', state="attached", timeout=3000)
            inventory_html = page.locator("#your-inventory").inner_html()
            assert "2" in inventory_html, "Inventory should show 2 Rope after selling 1"
            assert "3" not in inventory_html, "Inventory should not show 3 Rope anymore"

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
def test_sell_non_junk_shows_confirm_modal(live_server):
    """Selling a non-junk item shows a second confirm modal."""
    club, user, shop, character, item = _make_shop_with_loot()
    session_id = _session_id(user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/")
            page.wait_for_load_state("networkidle")

            # Click the Sell button for Rope (not marked as junk) in the inventory table.
            sell_button = page.locator(
                'table.wm-inventory-sell tr:has-text("Rope") td.actions a[aria-label="Sell Rope"]'
            ).first
            assert sell_button.count() == 1, "Sell button for Rope not found in inventory table"
            sell_button.click()

            # Wait for first modal (sell form) to appear.
            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="attached", timeout=3000
            )

            # Submit the sell form.
            sell_submit = page.locator('#app-modal button[type="submit"]:has-text("Sell as")').first
            assert sell_submit.count() == 1, "Sell submit button not found"
            sell_submit.click()

            # Should now show the confirm modal for non-junk items.
            page.wait_for_selector(
                "#app-modal .modal-dialog .modal-content", state="attached", timeout=3000
            )

            # The confirm modal should warn about non-junk.
            modal_content = page.locator("#app-modal .modal-content")
            confirm_html = modal_content.inner_html()
            assert "not marked as junk" in confirm_html.lower(), (
                "Confirm modal should warn about non-junk"
            )
            assert "Rope" in confirm_html, "Confirm modal should mention the item"

            # Click "Confirm" on the second modal.
            confirm_button = page.locator(
                '#app-modal button[type="submit"]:has-text("Confirm")'
            ).first
            # The button might say "Confirm" or "Sell anyway" - let's be flexible
            confirm_button = page.locator('#app-modal button[type="submit"]').last
            assert confirm_button.count() == 1, "Confirm button not found"
            confirm_button.click()

            # Modal should close and inventory should refresh to 2.
            page.wait_for_function(
                "() => !document.getElementById('app-modal').classList.contains('show')",
                timeout=3000,
            )
            page.wait_for_selector('#your-inventory:has-text("2")', state="attached", timeout=3000)
            inventory_html = page.locator("#your-inventory").inner_html()
            assert "2" in inventory_html, "Inventory should show 2 Rope after confirmed sell"

        finally:
            browser.close()
