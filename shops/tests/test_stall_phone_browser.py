"""Browser test: the stall page fits a phone, light and dark. Run with ``-m browser``."""

import pytest

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character, JunkMark
from shops.tests.test_shop_buy_button_browser import _session_id

LONG_NAME = "Silvered chandelier of the moon court"


def _seed():
    club = Club.objects.create(name="Demo", slug="demo")
    seller_user = User.objects.create_user("seller@example.com", password="demo-password")
    buyer_user = User.objects.create_user("buyer@example.com", password="demo-password")
    seller = Character.objects.create(
        club=club, owner=Membership.objects.create(user=seller_user, club=club), name="Borin"
    )
    buyer = Character.objects.create(
        club=club, owner=Membership.objects.create(user=buyer_user, club=club), name="Aria"
    )
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    chandelier = Item.objects.create(
        club=club, name=LONG_NAME, value_cp=25777, description="Hangs from a hook in the ceiling."
    )
    arrows = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        unit_name="arrows",
        is_stacked=True,
    )
    for character in (seller, buyer):
        for item, qty in ((rope, 5), (chandelier, 3), (arrows, 40)):
            record(character, "award", [Line(item=item, quantity=qty)])
    for item, qty in ((rope, 4), (chandelier, 3), (arrows, 40)):
        JunkMark.objects.create(character=seller, item=item, quantity=qty)
    seller.shop_open = True
    seller.save()
    return club, buyer_user, seller


_SCROLL_BOXES = """() => [...document.querySelectorAll('*')].filter(
  e => e.scrollWidth > e.clientWidth + 1 && ['auto', 'scroll'].includes(
    getComputedStyle(e).overflowX) && e !== document.scrollingElement
).map(e => [e.className, e.scrollWidth, e.clientWidth])"""

_SMALL = """() => [...document.querySelectorAll('a[href], button, input, select')].filter(e => {
  const b = e.getBoundingClientRect();
  const s = getComputedStyle(e);
  return b.width > 1 && b.height > 1 && s.visibility !== 'hidden'
    && (b.width < 43.5 || b.height < 43.5);
}).map(e => e.outerHTML.slice(0, 80))"""


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U1532")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 320])
def test_stall_page_fits_phone(live_server, scheme, width):
    from playwright.sync_api import sync_playwright

    club, user, seller = _seed()
    session_id = _session_id(user)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(
                color_scheme=scheme, viewport={"width": width, "height": 844}
            )
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}/c/{club.slug}/shops/stall/{seller.pk}/")
            page.wait_for_load_state("networkidle")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.evaluate(_SCROLL_BOXES) == []
            buys = page.locator(".wm-stall-card-buy a[data-app-modal]")
            assert buys.count() == 3
            for i in range(3):
                box = buys.nth(i).bounding_box()
                assert box["x"] >= 0 and box["x"] + box["width"] <= width, box
            assert page.evaluate(_SMALL) == []
            context.close()
        finally:
            browser.close()
