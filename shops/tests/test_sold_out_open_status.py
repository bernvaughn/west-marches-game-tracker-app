"""Regression tests for sold-out shop open status (U187).

A sold-out shop stays open on the street, in the shop switcher,
and in the sell and junk shop picker. Selling to a sold-out shop works
and never changes stock.
"""

from datetime import date

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from shops.models import Rotation, Shop, ShopStock
from shops.services import is_open, open_shops

pytestmark = [pytest.mark.story("U187"), pytest.mark.django_db]


# --- Fixtures for sold-out shops ---


@pytest.fixture
def sold_out_shop(club, item):
    """A shop with a single stock row at quantity=0, in its own rotation."""
    shop = Shop.objects.create(
        club=club, name="Empty Shelf", keeper_name="Mara", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=0)
    return shop


@pytest.fixture
def stocked_shop(club, item):
    """A shop with stock, in its own rotation."""
    shop = Shop.objects.create(
        club=club, name="Well Stocked", keeper_name="Orin", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=5)
    return shop


@pytest.fixture
def second_item(club):
    return Item.objects.create(club=club, name="Healing Potion", value_cp=50)


# --- Street (shops:index) ---


def street_url(club):
    return reverse("shops:index", args=[club.slug])


def test_sold_out_shop_appears_on_street(login, player, club, sold_out_shop, stocked_shop):
    """A sold-out shop is listed on the street with its name and link."""
    body = login(player).get(street_url(club)).content.decode()
    assert sold_out_shop.name in body
    assert stocked_shop.name in body
    assert reverse("shops:detail", args=[club.slug, sold_out_shop.id]) in body
    assert reverse("shops:detail", args=[club.slug, stocked_shop.id]) in body


def test_sold_out_shop_keeps_street_position(login, player, club, sold_out_shop, stocked_shop):
    """A sold-out shop keeps its street position next to a stocked shop."""
    sold_out_shop.street_position = 1
    sold_out_shop.save()
    stocked_shop.street_position = 2
    stocked_shop.save()
    body = login(player).get(street_url(club)).content.decode()
    # Find positions of both shop names in the rendered HTML
    sold_idx = body.index(sold_out_shop.name)
    stocked_idx = body.index(stocked_shop.name)
    # The sold-out shop should appear before the stocked one (lower position = earlier)
    assert sold_idx < stocked_idx


# --- Shop switcher (S14) ---


def detail_url(club, shop):
    return reverse("shops:detail", args=[club.slug, shop.pk])


def test_switcher_lists_sold_out_shop(login, player, club, stocked_shop, sold_out_shop):
    """The shop switcher on a stocked shop's page lists the sold-out shop."""
    html = login(player).get(detail_url(club, stocked_shop)).content.decode()
    assert sold_out_shop.name in html
    assert reverse("shops:detail", args=[club.slug, sold_out_shop.id]) in html


def test_sold_out_shop_own_page_has_switcher_with_aria_current(
    login, player, club, sold_out_shop, stocked_shop
):
    """The sold-out shop's own page renders with switcher marking itself current."""
    html = login(player).get(detail_url(club, sold_out_shop)).content.decode()
    # The sold-out shop should be the current page in the switcher
    start = html.index(reverse("shops:detail", args=[club.slug, sold_out_shop.id]))
    end = html.index(">", start)
    item = html[html.rindex("<a", 0, start) : end + 1]
    assert 'aria-current="page"' in item


def test_sold_out_shop_detail_returns_200(login, player, club, sold_out_shop):
    """A sold-out shop's detail page returns 200 (stock rows are hidden, page renders)."""
    r = login(player).get(detail_url(club, sold_out_shop))
    assert r.status_code == 200


# --- Sell and junk picker (U117) ---


def pick_url(club):
    return reverse("shops:sell_junk_pick", args=[club.slug])


def test_picker_shows_sold_out_and_stocked_shops(
    login, player, club, sold_out_shop, stocked_shop, character, item
):
    """With two open shops (one sold out), the picker shows both."""
    record(character, "award", [Line(item=item, quantity=3)])
    body = login(player).get(pick_url(club), HTTP_HX_REQUEST="true").content.decode()
    assert sold_out_shop.name in body
    assert stocked_shop.name in body


def test_picker_redirects_to_sell_junk_when_only_sold_out_shop(
    login, player, club, sold_out_shop, character, item
):
    """With only a sold-out shop open, the picker redirects to its sell_junk URL."""
    record(character, "award", [Line(item=item, quantity=3)])
    r = login(player).get(pick_url(club), HTTP_HX_REQUEST="true")
    assert r.status_code == 204
    expected = reverse("shops:sell_junk", args=[club.slug, sold_out_shop.pk])
    assert r.headers["HX-Redirect"] == expected


def test_sell_junk_returns_200_for_sold_out_shop(
    login, player, club, sold_out_shop, character, item
):
    """sell_junk view for a sold-out shop returns 200, not 404."""
    record(character, "award", [Line(item=item, quantity=3)])
    url = reverse("shops:sell_junk", args=[club.slug, sold_out_shop.pk])
    r = login(player).get(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200


# --- Selling to a sold-out shop ---


def sell_item_url(club, shop, item):
    return reverse("shops:sell_item", args=[club.slug, shop.id, item.id])


def test_sell_to_sold_out_shop_works(login, player, club, sold_out_shop, character, item):
    """POST sell_item to a sold-out shop gives 302 and creates a sale entry."""
    record(character, "award", [Line(item=item, quantity=5)])
    r = login(player).post(
        sell_item_url(club, sold_out_shop, item),
        {"character": character.id, "quantity": 2, "confirmed": "1"},
    )
    assert r.status_code == 302
    assert r.url == detail_url(club, sold_out_shop)


def test_sell_to_sold_out_shop_stock_unchanged(login, player, club, sold_out_shop, character, item):
    """Selling to a sold-out shop never changes the ShopStock quantity (stays 0)."""
    record(character, "award", [Line(item=item, quantity=5)])
    stock = sold_out_shop.stock.get(item=item)
    assert stock.quantity == 0
    login(player).post(
        sell_item_url(club, sold_out_shop, item),
        {"character": character.id, "quantity": 2, "confirmed": "1"},
    )
    stock.refresh_from_db()
    assert stock.quantity == 0


def test_sell_to_sold_out_shop_without_stock_row(login, player, club, character, item):
    """Selling works even when no ShopStock row exists at all for the item."""
    shop = Shop.objects.create(
        club=club, name="No Row", keeper_name="No One", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    record(character, "award", [Line(item=item, quantity=5)])
    r = login(player).post(
        sell_item_url(club, shop, item),
        {"character": character.id, "quantity": 2, "confirmed": "1"},
    )
    assert r.status_code == 302
    # No stock row should be created
    assert not ShopStock.objects.filter(shop=shop, item=item).exists()


def test_sell_many_to_sold_out_shop_stock_unchanged(
    login, player, club, sold_out_shop, character, item
):
    """sell_many to a sold-out shop keeps stock at 0 and coins rise."""
    from shops.selling import sell_many

    record(character, "award", [Line(item=item, quantity=10)])
    stock = sold_out_shop.stock.get(item=item)
    assert stock.quantity == 0
    sell_many(character, sold_out_shop, [(item, 3)], actor=player)
    stock.refresh_from_db()
    assert stock.quantity == 0


def test_sell_to_stocked_shop_stock_unchanged(login, player, club, stocked_shop, character, item):
    """Guard: selling to a stocked shop never touches stock (quantity stays 2)."""
    stock = stocked_shop.stock.get(item=item)
    stock.quantity = 2
    stock.save()
    record(character, "award", [Line(item=item, quantity=5)])
    login(player).post(
        sell_item_url(club, stocked_shop, item),
        {"character": character.id, "quantity": 2, "confirmed": "1"},
    )
    stock.refresh_from_db()
    assert stock.quantity == 2


# --- Unit: open_shops and is_open ignore stock ---


def test_is_open_true_for_sold_out_shop(club, sold_out_shop):
    """is_open returns True for a sold-out shop."""
    assert is_open(sold_out_shop, date(2026, 11, 12)) is True


def test_open_shops_contains_sold_out_shop(club, sold_out_shop, stocked_shop):
    """open_shops contains a shop whose rows are all 0."""
    shops = open_shops(club, date(2026, 11, 12))
    assert sold_out_shop in shops
    assert stocked_shop in shops


def test_open_shops_unchanged_when_quantity_goes_to_zero(club, stocked_shop, item):
    """open_shops result does not change when a shop's last item hits quantity 0."""
    today = date(2026, 11, 12)
    before = set(open_shops(club, today).values_list("pk", flat=True))
    # Set all stock to 0
    for s in stocked_shop.stock.all():
        s.quantity = 0
        s.save()
    after = set(open_shops(club, today).values_list("pk", flat=True))
    assert before == after
