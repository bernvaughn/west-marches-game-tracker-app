"""Shop page: sold-out rows stay, dimmed, with a badge and a banner (story U187).

Cases: row stays, badge text, no Buy link, banner when all live rows sold out,
no banner when partly sold, no banner with an unlimited row, empty state with no
rows, retired-only shop shows empty state, retired row ignored, fragment matches
detail, visually-hidden text, stale POST refused.
"""

import pytest
from django.urls import reverse

from shops.models import ShopStock

pytestmark = pytest.mark.django_db


def url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


def _zero_stock(stock):
    """Set a stock line to quantity 0 and return it refreshed."""
    stock.quantity = 0
    stock.save()
    return stock


@pytest.mark.story("U187")
def test_sold_out_row_stays_with_badge_and_no_buy(login, player, club, shop, always_open, stock):
    """A quantity-0 row stays in the table, shows the badge, and has no Buy link."""
    c = login(player)
    _zero_stock(stock)
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Rope" in body
    assert "Sold out" in body
    assert url("buy", club, shop.id, stock.id) not in body


@pytest.mark.story("U187")
def test_sold_out_row_has_visually_hidden_text(login, player, club, shop, always_open, stock):
    """Each sold-out row carries screen-reader text that it cannot be bought."""
    c = login(player)
    _zero_stock(stock)
    body = c.get(url("stock_fragment", club, shop.id) + "?view=table").content.decode()
    assert "cannot be bought" in body


@pytest.mark.story("U187")
def test_stocked_row_keeps_buy_link(login, player, club, shop, always_open, stock):
    """A stocked row still shows its Buy link and no Sold out badge."""
    c = login(player)
    body = c.get(url("stock_fragment", club, shop.id) + "?view=table").content.decode()
    assert "Rope" in body
    assert url("buy", club, shop.id, stock.id) in body
    assert "Sold out" not in body


@pytest.mark.story("U187")
def test_banner_when_all_live_rows_sold_out(login, player, club, shop, always_open, stock, item):
    """When every live row is 0, the banner \"Everything here has been sold.\" shows."""
    c = login(player)
    torch = item.__class__.objects.create(club=club, name="Torch", value_cp=10)
    ShopStock.objects.create(shop=shop, item=torch, quantity=0)
    _zero_stock(stock)
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Everything here has been sold." in body


@pytest.mark.story("U187")
def test_no_banner_when_partly_sold(login, player, club, shop, always_open, stock, item):
    """A partly sold-out shop shows no banner."""
    c = login(player)
    torch = item.__class__.objects.create(club=club, name="Torch", value_cp=10)
    ShopStock.objects.create(shop=shop, item=torch, quantity=3)
    _zero_stock(stock)
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Everything here has been sold." not in body


@pytest.mark.story("U187")
def test_no_banner_with_unlimited_row(
    login, player, club, shop, always_open, stock, unlimited_stock
):
    """An unlimited row means the shop is not sold out, so no banner."""
    c = login(player)
    _zero_stock(stock)
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Everything here has been sold." not in body


@pytest.mark.story("U187")
def test_empty_state_when_no_rows(login, player, club, shop, always_open):
    """No live rows at all keeps \"Nothing in stock right now.\" and no banner."""
    c = login(player)
    ShopStock.objects.filter(shop=shop).delete()
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Nothing in stock right now." in body
    assert "Everything here has been sold." not in body


@pytest.mark.story("U187")
def test_retired_only_shop_shows_empty_state(login, player, club, shop, always_open, item):
    """A shop with only retired rows at 0 shows the empty state and no banner."""
    c = login(player)
    retired = item.__class__.objects.create(club=club, name="Relic", value_cp=10, retired=True)
    ShopStock.objects.create(shop=shop, item=retired, quantity=0)
    ShopStock.objects.filter(shop=shop).exclude(item=retired).delete()
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Nothing in stock right now." in body
    assert "Everything here has been sold." not in body


@pytest.mark.story("U187")
def test_retired_row_ignored_when_others_sold(login, player, club, shop, always_open, stock, item):
    """Retired rows do not count; a live row at 0 still makes the shop sold out."""
    c = login(player)
    retired = item.__class__.objects.create(club=club, name="Relic", value_cp=10, retired=True)
    ShopStock.objects.create(shop=shop, item=retired, quantity=0)
    _zero_stock(stock)
    body = c.get(url("stock_fragment", club, shop.id)).content.decode()
    assert "Everything here has been sold." in body
    assert "Rope" in body


@pytest.mark.story("U187")
def test_fragment_matches_detail(login, player, club, shop, always_open, stock):
    """The stock fragment and the detail page render the same banner and rows."""
    c = login(player)
    _zero_stock(stock)
    fragment = c.get(url("stock_fragment", club, shop.id)).content.decode()
    detail = c.get(url("detail", club, shop.id)).content.decode()
    assert "Everything here has been sold." in fragment
    assert "Everything here has been sold." in detail
    assert "Rope" in fragment
    assert "Rope" in detail


@pytest.mark.story("U187")
def test_stale_post_to_sold_out_row_refused(
    login, player, club, shop, always_open, stock, rich_character
):
    """A stale POST to buy a quantity-0 row answers \"Already sold.\"."""
    c = login(player)
    _zero_stock(stock)
    resp = c.post(
        url("buy", club, shop.id, stock.id),
        {"character": rich_character.pk, "quantity": 1},
    )
    assert resp.status_code == 200
    assert "Already sold: someone bought the last one." in resp.content.decode()
