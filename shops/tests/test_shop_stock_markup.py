"""Render check for the changed stock and toolbar markup.

Covers: Amount cell class, inline stock under item name, sold-out badge inline,
toolbar search field wrapper, afford label wrapping the checkbox, Need N more note.
"""

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from shops.models import ShopStock

pytestmark = pytest.mark.django_db


def url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


@pytest.mark.story("S1")
def test_amount_cell_has_wm_stock_qty(login, player, club, shop, always_open, stock):
    """The Amount <td> carries wm-stock-qty and the header string is unchanged."""
    c = login(player)
    body = c.get(url("detail", club, shop.id) + "?view=table").content.decode()
    assert '<th scope="col" class="num">Amount in stock</th>' in body
    assert 'class="num wm-stock-qty"' in body


@pytest.mark.story("S1")
def test_inline_stock_under_item_name(login, player, club, shop, always_open, stock):
    """The Item cell carries wm-stock-qty-inline with the quantity."""
    c = login(player)
    body = c.get(url("detail", club, shop.id) + "?view=table").content.decode()
    assert 'class="wm-stock-qty-inline"' in body
    assert "d-block wm-stock-qty-inline" not in body
    assert "In stock: 2" in body


@pytest.mark.story("S1")
def test_inline_stock_unlimited(login, player, club, shop, always_open, unlimited_stock):
    """An unlimited row shows "Unlimited" inline."""
    c = login(player)
    body = c.get(url("detail", club, shop.id) + "?view=table").content.decode()
    assert 'class="wm-stock-qty-inline"' in body
    assert "d-block wm-stock-qty-inline" not in body
    assert "Unlimited" in body


@pytest.mark.story("U187")
def test_sold_out_row_badge_inline_once(login, player, club, shop, always_open, stock):
    """A sold-out row carries the badge inline and "cannot be bought" once."""
    stock.quantity = 0
    stock.save()
    c = login(player)
    body = c.get(url("detail", club, shop.id) + "?view=table").content.decode()
    assert 'class="wm-stock-qty-inline"' in body
    assert "d-block wm-stock-qty-inline" not in body
    assert "Sold out" in body
    assert "cannot be bought" in body


@pytest.mark.story("S1")
def test_need_more_note_renders(login, player, club, shop, always_open, stock, character):
    """A "Need N more" note still renders in the Price cell."""
    record(character, "award", [Line(coins=10)])
    torch = Item.objects.create(club=club, name="Torch", value_cp=100)
    ShopStock.objects.create(shop=shop, item=torch, quantity=1, sell_percent=100)
    c = login(player)
    body = c.get(url("detail", club, shop.id) + "?view=table").content.decode()
    assert "wm-shop-need" in body


@pytest.mark.story("S1")
def test_toolbar_search_field_and_afford_label(
    login, player, club, shop, always_open, stock, character
):
    """The toolbar has wm-shop-search-field and the afford label wraps the checkbox."""
    # Create 10+ rows so the search field renders.
    for i in range(10):
        item = Item.objects.create(club=club, name=f"Item {i}", value_cp=10)
        ShopStock.objects.create(shop=shop, item=item, quantity=1)
    c = login(player)
    body = c.get(url("detail", club, shop.id)).content.decode()
    assert 'class="wm-shop-search-field"' in body
    assert 'id="shop-stock-q"' in body
    assert 'id="shop-stock-afford"' in body
    assert 'for="shop-stock-afford"' in body
