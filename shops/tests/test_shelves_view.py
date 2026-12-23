"""Tests for the shelves view markup, CSS hooks and the view switch (U256-U262, U267)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_item_tag
from ledger.tests.helpers import coin_plain
from shops.models import ShopStock
from shops.tests.conftest import make_departments
from shops.view_mode import SHELVES, TABLE

pytestmark = pytest.mark.django_db


def detail_url(club, shop, view=None):
    url = reverse("shops:detail", args=[club.slug, shop.id])
    return f"{url}?view={view}" if view else url


def fragment_url(club, shop, view=None):
    url = reverse("shops:stock_fragment", args=[club.slug, shop.id])
    return f"{url}?view={view}" if view else url


@pytest.mark.story("U256")
def test_table_view_shows_show_shelves_link(login, player, club, shop, always_open, stock):
    body = login(player).get(detail_url(club, shop, TABLE)).content.decode()
    assert ">Show shelves<" in body
    assert "Showing table" in body
    assert 'class="wm-shelf-department"' not in body
    assert "wm-shop-stock" in body


@pytest.mark.story("U256")
def test_shelves_view_shows_show_table_link_and_status(
    login, player, club, shop, always_open, stock
):
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert ">Show table<" in body
    assert "Showing shelves" in body
    assert 'class="wm-shelf-department"' in body


@pytest.mark.story("U256")
def test_view_query_param_sets_remembered_cookie(login, player, club, shop, always_open, stock):
    resp = login(player).get(detail_url(club, shop, "shelves"))
    assert resp.cookies["wm_shop_view"].value == "shelves"
    resp = login(player).get(detail_url(club, shop, "table"))
    assert resp.cookies["wm_shop_view"].value == "table"


@pytest.mark.story("U256")
def test_remembered_cookie_selects_view(login, player, club, shop, always_open, stock):
    client = login(player)
    client.cookies["wm_shop_view"] = "shelves"
    body = client.get(detail_url(club, shop)).content.decode()
    assert "Showing shelves" in body
    assert 'class="wm-shelf-department"' in body


@pytest.mark.story("U255")
def test_empty_shop_shows_empty_state_without_switch(login, player, club, shop, always_open):
    body = login(player).get(detail_url(club, shop)).content.decode()
    assert "Show table" not in body
    assert "Nothing in stock right now." in body


@pytest.mark.story("U257")
def test_shelf_item_shows_placeholder_icon_name_and_price(
    login, player, club, shop, always_open, stock
):
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert 'class="wm-shelf-item"' in body
    assert "bi-box" in body  # neutral placeholder icon when the item has no symbol
    assert "Rope" in body
    assert "1 gp" in body  # 100 cp at sell_percent=100


@pytest.mark.story("U257")
def test_shelf_item_uses_item_symbol_when_present(login, player, club, shop, always_open):
    sword = Item.objects.create(club=club, name="Sword", value_cp=1500, symbol="⚔")
    ShopStock.objects.create(shop=shop, item=sword, quantity=1)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert "⚔" in body
    assert "15 gp" in body


@pytest.mark.story("U258")
def test_buyable_item_control_opens_buy_modal(
    login, rich_character, club, shop, always_open, stock
):
    body = login(rich_character.owner.user).get(detail_url(club, shop, "shelves")).content.decode()
    buy_url = reverse("shops:buy", args=[club.slug, shop.id, stock.id])
    assert f'hx-get="{buy_url}"' in body
    assert "data-app-modal" in body
    assert ". Buy." in body
    # the sibling "i" control opens the details modal, and the two never nest
    details_modal = reverse("items:details_modal", args=[club.slug, stock.item.id])
    assert details_modal in body
    assert 'class="wm-shelf-info"' in body


@pytest.mark.story("U258")
def test_sold_out_item_control_opens_details(login, player, club, shop, always_open, item):
    sold = ShopStock.objects.create(shop=shop, item=item, quantity=0)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    buy_url = reverse("shops:buy", args=[club.slug, shop.id, sold.id])
    assert f'hx-get="{buy_url}"' not in body
    assert "sold out. Details." in body


@pytest.mark.story("U260")
def test_item_goes_in_highest_ranked_department_only(login, player, club, shop, always_open, item):
    weapon = make_item_tag(club, "Weapon")
    potion = make_item_tag(club, "Potion")
    item.tags.add(weapon, potion)
    make_departments(shop, potion, weapon)  # potion ranks first
    ShopStock.objects.create(shop=shop, item=item, quantity=1)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert body.count("data-stock-row") == 1  # exactly one shelf item
    section = body[body.index(f'data-department="{potion.pk}"') :]
    assert "Rope" in section.split("</section>")[0]


@pytest.mark.story("U261")
def test_department_headings_in_priority_order_general_last_empty_hidden(
    login, player, club, shop, always_open
):
    weapon = make_item_tag(club, "Weapon")
    potion = make_item_tag(club, "Potion")
    armor = make_item_tag(club, "Armor")
    make_departments(shop, weapon, potion, armor)
    sword = Item.objects.create(club=club, name="Sword", value_cp=1500)
    sword.tags.add(weapon)
    ShopStock.objects.create(shop=shop, item=sword, quantity=1)
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    ShopStock.objects.create(shop=shop, item=rope, quantity=1)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert body.index(">Weapon<") < body.index('data-department="general"')
    assert 'data-department="general"' in body
    assert "Potion" not in body  # empty department heading hidden
    assert "Armor" not in body


@pytest.mark.story("U267")
def test_shop_without_departments_shows_one_plain_shelf_without_heading(
    login, player, club, shop, always_open, stock
):
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert body.count('class="wm-shelf-department"') == 1
    assert 'data-department="plain"' in body
    assert "<h2" not in body.split('class="wm-shelf-department"')[1].split("</section>")[0]
    assert "Rope" in body


@pytest.mark.story("U262")
def test_sold_out_stays_on_shelf_dimmed_with_badge(login, player, club, shop, always_open, item):
    ShopStock.objects.create(shop=shop, item=item, quantity=0)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert "wm-stock-row--sold-out" in body
    assert "Sold out" in body


@pytest.mark.story("U262")
def test_limited_stock_shows_amount_left(login, player, club, shop, always_open):
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    ShopStock.objects.create(shop=shop, item=torch, quantity=3)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert "3 left" in body


@pytest.mark.story("U262")
def test_unlimited_stock_shows_no_amount(login, player, club, shop, always_open, unlimited_stock):
    # Use fragment to avoid false positives from other page sections
    body = login(player).get(fragment_url(club, shop, "shelves")).content.decode()
    assert "left" not in body


@pytest.mark.story("U262")
def test_stacked_item_shows_bundle_label(login, player, club, shop, always_open):
    arrows = Item.objects.create(
        club=club, name="Arrow", value_cp=5, is_stacked=True, unit_name="arrow"
    )
    ShopStock.objects.create(shop=shop, item=arrows, quantity=100, bundle_units=20)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert "bundle of 20" in body


@pytest.mark.story("U267")
def test_shelves_query_count_does_not_grow_with_rows(
    login, rich_character, club, shop, always_open, item
):
    client = login(rich_character.owner.user)
    ShopStock.objects.create(shop=shop, item=item, quantity=2)
    url = fragment_url(club, shop, "shelves")
    with CaptureQueriesContext(connection) as ctx1:
        client.get(url)
    q1 = len(ctx1.captured_queries)
    for i in range(9):
        extra = Item.objects.create(club=club, name=f"Thing {i}", value_cp=10)
        ShopStock.objects.create(shop=shop, item=extra, quantity=1)
    with CaptureQueriesContext(connection) as ctx2:
        client.get(url)
    q2 = len(ctx2.captured_queries)
    # Warm requests may be cheaper (one-time setup queries); the key is
    # that query count does not grow proportionally with row count.
    assert q2 - q1 <= 5, f"Query count changed from {q1} to {q2}"


@pytest.mark.story("U255")
def test_default_shop_shows_shelves_and_shared_panels(
    login, rich_character, club, shop, always_open, stock
):
    stock.quantity = 0
    stock.save(update_fields=["quantity"])
    client = login(rich_character.owner.user)
    body = client.get(detail_url(club, shop)).content.decode()

    assert 'class="wm-shelf-item"' in body
    assert "wm-shop-stock" not in body
    assert 'class="wm-shop-banner ' in body
    assert 'id="stock" class="wm-shop-counter"' in body
    assert 'class="wm-shop-balance"' in body
    assert "10 gp" in body
    assert "Everything here has been sold." in body
    assert 'id="your-inventory-title" class="h4">Your inventory<' in body


@pytest.mark.story("U255")
@pytest.mark.parametrize(
    ("view", "layout_class", "other_layout_class"),
    [
        (SHELVES, "wm-shelf-item", "wm-shop-stock"),
        (TABLE, "wm-shop-stock", "wm-shelf-item"),
    ],
)
def test_stock_swap_after_purchase_preserves_view(
    login, rich_character, club, shop, always_open, stock, view, layout_class, other_layout_class
):
    client = login(rich_character.owner.user)
    client.get(detail_url(club, shop, view))
    buy_url = reverse("shops:buy", args=[club.slug, shop.id, stock.id])
    response = client.post(
        buy_url, {"quantity": 1, "expected_price": 100}, headers={"HX-Request": "true"}
    )
    assert response.headers["HX-Redirect"] == detail_url(club, shop)
    stock.refresh_from_db()
    assert stock.quantity == 1

    response = client.get(fragment_url(club, shop), headers={"HX-Request": "true"})
    assert response.status_code == 200
    body = coin_plain(response.content.decode())
    assert layout_class in body
    assert other_layout_class not in body
    assert 'class="wm-shop-balance"' in body
    assert "9 gp" in body


@pytest.mark.story("U261")
def test_department_heading_starts_with_capital_letter(login, player, club, shop, always_open):
    ammo = make_item_tag(club, "ammunition")
    make_departments(shop, ammo)
    arrow = Item.objects.create(club=club, name="Arrow", value_cp=5)
    arrow.tags.add(ammo)
    ShopStock.objects.create(shop=shop, item=arrow, quantity=1)
    body = login(player).get(detail_url(club, shop, "shelves")).content.decode()
    assert f'<h2 id="wm-shelf-heading-{ammo.pk}">Ammunition</h2>' in body
    assert f'data-department="{ammo.pk}"' in body
