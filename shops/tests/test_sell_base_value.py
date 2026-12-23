"""Sell dialog shows base value and shop buy percentage."""

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from ledger.tests.helpers import coin_plain
from shops.models import ShopStock

pytestmark = [pytest.mark.django_db]


def url(club, shop, item):
    return reverse("shops:sell_item", args=[club.slug, shop.id, item.id])


def post(c, club, shop, character, item, quantity, **headers):
    data = {"character": character.id, "quantity": quantity}
    return c.post(url(club, shop, item), data, **headers)


def _award(character, item, quantity, coins=100):
    record(character, "award", [Line(item=item, quantity=quantity), Line(coins=coins)])


def _make_stacked(club, name, unit_name, value_cp, value_units):
    return Item.objects.create(
        club=club,
        name=name,
        is_stacked=True,
        unit_name=unit_name,
        value_cp=value_cp,
        value_units=value_units,
    )


@pytest.fixture
def parchment(club):
    """Parchment: 100 cp per 10 sheets."""
    return _make_stacked(club, "Parchment", "sheet", 100, 10)


# --- browse modal (GET with HX-Request) ---------------------------------


def test_browse_modal_shows_base_value_and_buy_percent(
    club, player, login, character, shop, always_open, item
):
    _award(character, item, 3)
    c = login(player)
    r = c.get(url(club, shop, item), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = coin_plain(r.content.decode())
    assert "Base value" in body
    assert "1 gp" in body  # item.value_cp == 100
    assert "Shop pays" in body
    assert "50% of base value" in body


# --- confirm modal and confirm page -------------------------------------


def test_confirm_modal_shows_base_value_and_buy_percent(
    club, player, login, character, shop, always_open, item
):
    _award(character, item, 3)
    c = login(player)
    r = post(c, club, shop, character, item, 1, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = coin_plain(r.content.decode())
    assert "Base value" in body
    assert "1 gp" in body
    assert "Shop pays" in body
    assert "50% of base value" in body


def test_confirm_page_shows_base_value_and_buy_percent(
    club, player, login, character, shop, always_open, item
):
    _award(character, item, 3)
    c = login(player)
    r = post(c, club, shop, character, item, 1)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Base value" in body
    assert "1 gp" in body
    assert "Shop pays" in body
    assert "50% of base value" in body


# --- stock override vs shop default -------------------------------------


def test_stock_override_wins_over_shop_default(
    club, player, login, character, shop, always_open, item
):
    ShopStock.objects.create(shop=shop, item=item, buy_percent=80)
    _award(character, item, 3)
    c = login(player)
    r = c.get(url(club, shop, item), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "80% of base value" in body
    assert "50% of base value" not in body


def test_null_override_stock_row_falls_back_to_shop_default(
    club, player, login, character, shop, always_open, item
):
    ShopStock.objects.create(shop=shop, item=item)  # buy_percent is null
    _award(character, item, 3)
    c = login(player)
    r = c.get(url(club, shop, item), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "50% of base value" in body


# --- stacked item: base value per unit ----------------------------------


def test_stacked_item_shows_base_value_per_unit(
    club, player, login, character, shop, always_open, parchment
):
    _award(character, parchment, 10)
    c = login(player)
    r = c.get(url(club, shop, parchment), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = coin_plain(r.content.decode())
    assert "Base value per 10 sheet" in body
    assert "1 gp" in body  # value_cp == 100 per 10 sheets


def test_stacked_base_value_matches_price_paid(
    club, player, login, character, shop, always_open, parchment
):
    """floor(value_cp * units * pct / (100 * value_units)) equals the total shown."""
    _award(character, parchment, 10)
    c = login(player)
    quantity = 5
    # floor(value_cp * units * pct / (100 * value_units)) = floor(100 * 5 * 50 / 1000) = 25 cp
    r = post(c, club, shop, character, parchment, quantity, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = coin_plain(r.content.decode())
    assert "Base value" in body
    assert "1 gp" in body  # base value per 10 sheets
    assert "50% of base value" in body
    # total shown: 25 cp = "2 sp 5 cp" (rendered with coin spans)
    assert "2 sp" in body and "5 cp" in body


# --- 100% and 0% shops --------------------------------------------------


def test_100_percent_shop_shows_full_base_value(
    club, player, login, character, shop, always_open, item
):
    shop.buy_percent = 100
    shop.save()
    _award(character, item, 3)
    c = login(player)
    r = c.get(url(club, shop, item), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = coin_plain(r.content.decode())
    assert "100% of base value" in body
    assert "1 gp" in body  # base value equals price paid


def test_0_percent_shop_shows_zero_without_error(
    club, player, login, character, shop, always_open, parchment
):
    shop.buy_percent = 0
    shop.save()
    _award(character, parchment, 10)
    c = login(player)
    r = c.get(url(club, shop, parchment), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "0% of base value" in body
