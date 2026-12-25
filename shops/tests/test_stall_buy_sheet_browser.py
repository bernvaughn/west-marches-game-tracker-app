"""Browser test: the player stall buy sheet on a phone and on a desktop, light and dark.

Run with ``-m browser``.
"""

import pytest

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character, JunkMark
from shops.tests.test_shop_buy_button_browser import _session_id


def _make_stall(coins):
    club = Club.objects.create(name="Demo", slug="demo")
    seller_user = User.objects.create_user("seller@example.com", password="demo-password")
    buyer_user = User.objects.create_user("buyer@example.com", password="demo-password")
    seller_member = Membership.objects.create(user=seller_user, club=club)
    buyer_member = Membership.objects.create(user=buyer_user, club=club)
    seller = Character.objects.create(club=club, owner=seller_member, name="Borin")
    buyer = Character.objects.create(club=club, owner=buyer_member, name="Aria")
    item = Item.objects.create(club=club, name="Rope", value_cp=100)
    record(seller, "award", [Line(item=item, quantity=5)])
    JunkMark.objects.create(character=seller, item=item, quantity=4)
    seller.shop_open = True
    seller.save()
    record(buyer, "award", [Line(coins=coins)])
    return club, buyer_user, seller


def _open_sheet(page, live_server, club, seller):
    page.goto(f"{live_server.url}/c/{club.slug}/shops/stall/{seller.pk}/")
    page.wait_for_load_state("networkidle")
    page.locator(".wm-stall-card-buy a[data-app-modal]").first.click()
    page.wait_for_selector("#app-modal.show .wm-qty-stepper")
    page.wait_for_timeout(500)


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U689")
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_stall_buy_sheet_layout(live_server, scheme):
    from playwright.sync_api import sync_playwright

    club, user, seller = _make_stall(100000)
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width, height in ((390, 844), (1280, 800)):
                context = browser.new_context(
                    color_scheme=scheme, viewport={"width": width, "height": height}
                )
                context.add_cookies(
                    [{"name": "sessionid", "value": session_id, "url": live_server.url}]
                )
                page = context.new_page()
                try:
                    _open_sheet(page, live_server, club, seller)
                    before = page.locator("#buy-summary .wm-buy-total").inner_text()
                    page.locator('#app-modal [data-wm-step="1"]').click()
                    page.wait_for_function(
                        "(b) => document.querySelector('#buy-summary .wm-buy-total')"
                        ".textContent.trim() !== b",
                        arg=before.strip(),
                    )
                    for sel in ('[data-wm-step="1"]', '[data-wm-step="-1"]'):
                        box = page.locator(f"#app-modal {sel}").bounding_box()
                        assert box["width"] >= 44 and box["height"] >= 44, box
                    details = page.locator("#app-modal details.wm-price-details")
                    assert details.get_attribute("open") is None
                    content = page.locator("#app-modal .modal-content").bounding_box()
                    if width == 390:
                        assert abs(content["y"] + content["height"] - height) <= 1, content
                        assert content["height"] < height, content
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= window.innerWidth"
                    )
                finally:
                    context.close()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U689")
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_stall_buy_sheet_short(live_server, scheme):
    from playwright.sync_api import sync_playwright

    club, user, seller = _make_stall(100)
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(
                color_scheme=scheme, viewport={"width": 390, "height": 844}
            )
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            _open_sheet(page, live_server, club, seller)
            page.locator('#app-modal [data-wm-step="1"]').click()
            page.wait_for_selector("#buy-summary .wm-buy-short")
            assert "You need" in page.locator(".wm-buy-short").inner_text()
            context.close()
        finally:
            browser.close()
