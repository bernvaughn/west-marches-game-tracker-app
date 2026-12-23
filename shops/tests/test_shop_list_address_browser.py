"""Browser tests: shop search, afford and the view switch keep the page (U964)."""

import pytest
from django.test import Client
from django.utils import timezone

from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopStock

WIDTHS = [390, 1280]


def _setup(live_server):
    club = Club.objects.create(name="Demo", slug="demo-address")
    user = User.objects.create_user("addr@example.com", password="demo-password")
    member = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=member, name="Boris")
    record(character, "award", [Line(coins=200)])
    shop = Shop.objects.create(club=club, name="General Store")
    rotation = Rotation.objects.create(club=club, name="Always", open_date=timezone.localdate())
    rotation.shops.add(shop)
    for i in range(12):
        item = Item.objects.create(club=club, name=f"Item {i}", value_cp=100 * (i + 1))
        ShopStock.objects.create(shop=shop, item=item, quantity=1, sell_percent=100)
    client = Client()
    client.force_login(user)
    sid = client.cookies["sessionid"].value
    return club, shop, sid, f"{live_server.url}/c/{club.slug}/shops/{shop.id}/"


def _visible_rows(page):
    return page.locator("#stock [data-stock-row]:visible").count()


@pytest.fixture
def shop_page(live_server):
    from playwright.sync_api import sync_playwright

    club, shop, sid, base = _setup(live_server)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        def make(width, js=True):
            context = browser.new_context(
                viewport={"width": width, "height": 900}, java_script_enabled=js
            )
            context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
            return context.new_page()

        yield make, base
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U964")
@pytest.mark.parametrize("width", WIDTHS)
def test_search_and_afford_write_the_address(shop_page, width):
    make, base = shop_page
    page = make(width)
    console = []
    page.on("console", lambda m: console.append(m.text))
    page.goto(base)
    page.wait_for_load_state("networkidle")
    total = _visible_rows(page)
    length = page.evaluate("history.length")
    page.evaluate("window.marker = 1")
    page.fill("#shop-stock-q", "Item 1")
    assert _visible_rows(page) < total
    assert "q=Item+1" in page.url
    page.check("#shop-stock-afford")
    assert "afford=1" in page.url
    assert page.evaluate("history.length") == length
    assert page.evaluate("window.marker") == 1
    page.fill("#shop-stock-q", "")
    page.uncheck("#shop-stock-afford")
    assert "q=" not in page.url and "afford" not in page.url
    assert _visible_rows(page) == total
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert not any("CSP" in m or "unsafe-eval" in m for m in console), console


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U964")
@pytest.mark.parametrize("width", WIDTHS)
def test_address_opens_with_filter_and_view(shop_page, width):
    make, base = shop_page
    page = make(width)
    page.goto(base + "?view=table&q=Item+1&afford=1")
    page.wait_for_load_state("networkidle")
    assert page.locator("#stock table").count() == 1
    assert page.input_value("#shop-stock-q") == "Item 1"
    assert page.is_checked("#shop-stock-afford")
    assert page.locator("#stock tr[data-stock-row][hidden]").count() > 0


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U964")
@pytest.mark.parametrize("width", WIDTHS)
def test_view_switch_swaps_only_the_list_and_back_restores(shop_page, width):
    make, base = shop_page
    page = make(width)
    page.goto(base)
    page.wait_for_load_state("networkidle")
    page.evaluate(
        "window.h1 = document.querySelector('h1');"
        "window.keeper = document.querySelector('.wm-shop-keeper-figure');"
    )
    page.fill("#shop-stock-q", "Item 1")
    page.click("#shop-view-switch")
    page.wait_for_selector("#stock table")
    assert page.evaluate("document.querySelector('h1') === window.h1")
    assert page.evaluate(
        "window.keeper === null"
        " || document.querySelector('.wm-shop-keeper-figure') === window.keeper"
    )
    assert "view=table" in page.url and "q=Item+1" in page.url
    assert page.inner_text("#shop-view-switch") == "Show shelves"
    assert page.inner_text("#shop-view-status") == "Showing table"
    assert page.evaluate("document.activeElement.id") == "shop-view-switch"
    cookies = {c["name"]: c["value"] for c in page.context.cookies()}
    assert cookies["wm_shop_view"] == "table"

    page.go_back()
    page.wait_for_selector("#stock li[data-stock-row]", state="attached")
    assert page.inner_text("#shop-view-switch") == "Show table"
    assert page.input_value("#shop-stock-q") == "Item 1"
    assert page.locator("#stock [data-stock-row][hidden]").count() > 0
    page.evaluate("htmx.trigger(document.body, 'shopStockChanged')")
    page.wait_for_timeout(500)
    assert page.locator("#stock li[data-stock-row]").count() > 0
    assert page.locator("#stock table").count() == 0

    page.go_forward()
    page.wait_for_selector("#stock table")


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U964")
def test_buy_control_still_opens_modal_after_switch(shop_page):
    make, base = shop_page
    page = make(390)
    page.goto(base)
    page.wait_for_load_state("networkidle")
    page.click("#shop-view-switch")
    page.wait_for_selector("#stock table")
    page.locator('#stock a[hx-get*="/buy/"]:visible').first.click()
    page.wait_for_selector("#app-modal .modal-content form", state="visible")


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U964")
def test_view_switch_link_works_without_javascript(shop_page):
    make, base = shop_page
    page = make(390, js=False)
    page.goto(base)
    page.click("#shop-view-switch")
    page.wait_for_load_state()
    assert "view=table" in page.url
    assert page.locator("#stock table").count() == 1
