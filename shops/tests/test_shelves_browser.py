"""Browser coverage for the default shop layout, remembered view choice,
and shelf search/afford filters (U263)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from items.models import Item
from items.tests.factories import make_item_tag
from ledger.services import Line, record
from shops.models import Rotation, Shop, ShopStock
from shops.tests.conftest import make_departments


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


def _seed_shelves_shop(club, user):
    """Create a shop with departments and items at varying prices for filter testing."""
    shop = Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    rotation = Rotation.objects.create(club=club, name="Always", open_date=timezone.localdate())
    rotation.shops.add(shop)

    # Two departments: Weaponry (priority 0) and Potions (priority 1)
    weapon_tag = make_item_tag(club, "Weaponry")
    potion_tag = make_item_tag(club, "Potions")
    make_departments(shop, weapon_tag, potion_tag)

    # Weaponry items: 3 affordable (50cp), 2 dearer (200cp)
    for n in range(3):
        item = Item.objects.create(club=club, name=f"Dagger {n}", value_cp=50)
        item.tags.add(weapon_tag)
        ShopStock.objects.create(shop=shop, item=item, quantity=1, sell_percent=100)
    for n in range(2):
        item = Item.objects.create(club=club, name=f"Longsword {n}", value_cp=200)
        item.tags.add(weapon_tag)
        ShopStock.objects.create(shop=shop, item=item, quantity=1, sell_percent=100)

    # Potions items: 2 affordable (50cp), 2 dearer (200cp)
    for n in range(2):
        item = Item.objects.create(club=club, name=f"Potion {n}", value_cp=50)
        item.tags.add(potion_tag)
        ShopStock.objects.create(shop=shop, item=item, quantity=1, sell_percent=100)
    for n in range(3):
        item = Item.objects.create(club=club, name=f"Elixir {n}", value_cp=200)
        item.tags.add(potion_tag)
        ShopStock.objects.create(shop=shop, item=item, quantity=1, sell_percent=100)

    return shop


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U263")
def test_shelves_search_and_afford_filter(live_server, login, club):
    """Search and 'I can afford' work on shelves: hide items, hide empty departments,
    survive stock swap."""
    from django.contrib.auth import get_user_model
    from django.test import Client
    from playwright.sync_api import expect, sync_playwright

    from accounts.models import Membership
    from player_characters.models import Character

    # User with 100cp: can afford 50cp items, not 200cp items
    User = get_user_model()
    user = User.objects.create_user("filter@example.com", password="unused")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Aria")
    record(character, "award", [Line(coins=100)])

    shop = _seed_shelves_shop(club, user)

    def session_id(user):
        client = Client()
        client.force_login(user)
        return client.cookies["sessionid"].value

    sid = session_id(user)
    url = live_server.url + reverse("shops:detail", args=[club.slug, shop.id]) + "?view=shelves"

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
            page = context.new_page()
            try:
                page.goto(url)
                page.wait_for_load_state("networkidle")

                # Initial state: 10 items visible (5 affordable + 5 dearer), 2 departments
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(10)
                depts = page.locator("#stock .wm-shelf-department:not([hidden])")
                expect(depts).to_have_count(2)

                # Search for "Longsword" -> only 2 Longswords visible,
                # Weaponry dept visible, Potions hidden
                page.fill("#shop-stock-q", "Longsword")
                page.wait_for_timeout(300)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(2)
                depts = page.locator("#stock .wm-shelf-department:not([hidden])")
                expect(depts).to_have_count(1)
                expect(page.locator("#stock .wm-shelf-department:not([hidden])")).to_contain_text(
                    "Weaponry"
                )

                # Clear search -> all 10 items back, both departments
                page.fill("#shop-stock-q", "")
                page.wait_for_timeout(300)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(10)
                depts = page.locator("#stock .wm-shelf-department:not([hidden])")
                expect(depts).to_have_count(2)

                # Check 'I can afford' -> only 5 affordable items
                # (3 Dagger + 2 Potion), both departments
                page.check("#shop-stock-afford")
                page.wait_for_timeout(300)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(5)
                depts = page.locator("#stock .wm-shelf-department:not([hidden])")
                expect(depts).to_have_count(2)

                # Search + afford combined: "Dagger" + afford -> 3 Daggers, Weaponry only
                page.fill("#shop-stock-q", "Dagger")
                page.wait_for_timeout(300)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(3)
                depts = page.locator("#stock .wm-shelf-department:not([hidden])")
                expect(depts).to_have_count(1)
                expect(page.locator("#stock .wm-shelf-department:not([hidden])")).to_contain_text(
                    "Weaponry"
                )

                # Clear afford, keep search -> 3 Daggers (all affordable anyway)
                page.uncheck("#shop-stock-afford")
                page.wait_for_timeout(300)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(3)

                # Clear all -> back to 10 items
                page.fill("#shop-stock-q", "")
                page.wait_for_timeout(300)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(10)

                # Trigger stock swap (simulate buy) -> filters should re-apply
                page.check("#shop-stock-afford")
                page.fill("#shop-stock-q", "Longsword")
                page.wait_for_timeout(300)
                # Before swap: 0 items match (Longswords are dearer, afford is on)
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(0)
                no_match = page.locator(".wm-shop-no-matches")
                expect(no_match).to_be_visible()

                # Trigger stock swap event
                page.evaluate("() => htmx.trigger(document.body, 'shopStockChanged')")
                page.wait_for_timeout(500)

                # After swap: filters still apply, no match still shown
                expect(no_match).to_be_visible()
                items = page.locator("#stock li[data-stock-row]:not([hidden])")
                expect(items).to_have_count(0)

            finally:
                context.close()
        finally:
            browser.close()


_WORD_BREAK_JS = """() => {
  const broken = [];
  for (const el of document.querySelectorAll('.wm-shelf-item-name')) {
    const node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE) continue;
    for (const m of node.textContent.matchAll(/\\S+/g)) {
      const range = document.createRange();
      range.setStart(node, m.index);
      range.setEnd(node, m.index + m[0].length);
      const tops = new Set([...range.getClientRects()].map(r => Math.round(r.top)));
      if (tops.size > 1) broken.push(m[0]);
    }
  }
  return broken;
}"""


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U257")
@pytest.mark.story("U266")
def test_general_store_shelves_fit_names_at_four_widths(live_server, login, club, player):
    from playwright.sync_api import sync_playwright

    from shops.seeding import seed_default_general_store

    seed_default_general_store(club)
    shop = Shop.objects.get(club=club, name__iexact="General Store")
    client = login(player)
    url = live_server.url + reverse("shops:detail", args=[club.slug, shop.id]) + "?view=shelves"

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width, columns in ((390, 1), (768, 3), (1280, 5), (1600, 5)):
                context = browser.new_context(viewport={"width": width, "height": 900})
                context.add_cookies(
                    [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
                )
                page = context.new_page()
                page.goto(url)
                page.locator(".wm-shelf-item-name").first.wait_for()
                count = page.evaluate(
                    "getComputedStyle(document.querySelector('.wm-shelf'))"
                    ".gridTemplateColumns.split(' ').length"
                )
                assert count == columns, f"{width}px"
                assert page.evaluate(_WORD_BREAK_JS) == [], f"{width}px"
                assert page.evaluate("document.documentElement.scrollWidth") <= width
                context.close()
        finally:
            browser.close()
