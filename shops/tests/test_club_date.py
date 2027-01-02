from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from items.magic_types import MagicType
from ledger.services import Line, record
from shops.buying import buy
from shops.models import Rotation, Shop
from shops.selling import sell
from shops.services import ShopClosed, get_healing_potion_stock
from shops.templatetags.shop_tags import shop_switcher

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2500")]


@pytest.fixture(
    params=[
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), False),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), True),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), True),
    ]
)
def market_open(request, club, shop):
    club.timezone, moment, is_open = request.param
    club.save(update_fields=["timezone"])
    Rotation.objects.create(club=club, name="Market", open_date=date(2027, 1, 2)).shops.add(shop)
    with patch("django.utils.timezone.now", return_value=moment):
        yield is_open


def test_detail_switcher_uses_club_date(
    club, shop, market_open, login, player, django_assert_num_queries
):
    current = Shop.objects.create(club=club, name="Always open")
    Rotation.objects.create(club=club, name="Always", open_date=date(2026, 1, 1)).shops.add(current)

    response = login(player).get(reverse("shops:detail", args=[club.slug, current.pk]))
    assert response.status_code == 200
    with django_assert_num_queries(1):
        shops = list(shop_switcher(club, current)["open_shops"])
    link = reverse("shops:detail", args=[club.slug, shop.pk])
    assert (f'href="{link}"' in response.content.decode()) == market_open
    assert (shop in shops) == market_open


def test_buy_uses_club_date(rich_character, stock, market_open):
    if market_open:
        assert buy(rich_character, stock).shop == stock.shop
    else:
        with pytest.raises(ShopClosed):
            buy(rich_character, stock)


def test_sell_uses_club_date(character, shop, item, market_open):
    record(character, "award", [Line(item=item, quantity=1)])
    if market_open:
        assert sell(character, shop, item).shop == shop
    else:
        with pytest.raises(ShopClosed):
            sell(character, shop, item)


def test_healing_potion_stock_uses_club_date(club, stock, market_open):
    stock.item.magic_type = MagicType.POTION
    stock.item.save(update_fields=["magic_type"])
    assert get_healing_potion_stock(club).exists() == market_open
