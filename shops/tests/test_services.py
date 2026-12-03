import datetime

import pytest

from items.magic_types import MagicType
from items.models import Item
from shops.models import Rotation, Shop, ShopStock
from shops.services import (
    buy_price,
    get_healing_potion_stock,
    has_healing_potions,
    open_shops,
    percent_price,
    sell_price,
)

pytestmark = pytest.mark.story("FOUNDATION")


@pytest.mark.parametrize(
    "value, pct, expected",
    [(100, 50, 50), (5, 50, 2), (1, 50, 1), (0, 50, 0), (199, 100, 199), (7, 0, 1)],
)
def test_percent_price(value, pct, expected):
    assert percent_price(value, pct) == expected


@pytest.fixture
def shop(club):
    return Shop.objects.create(club=club, name="S", sell_percent=120, buy_percent=40)


def test_sell_price(shop, item):
    stock = ShopStock.objects.create(shop=shop, item=item)
    assert sell_price(stock) == 120
    stock.sell_percent = 150
    assert sell_price(stock) == 150


def test_buy_price(shop, item):
    assert buy_price(shop, item) == 40
    stock = ShopStock.objects.create(shop=shop, item=item)
    assert buy_price(shop, item) == 40
    stock.buy_percent = 75
    stock.save()
    assert buy_price(shop, item) == 75


def d(day, month=1):
    return datetime.date(2030, month, day)


def rotate(club, shop, open_date, close_date=None):
    r = Rotation.objects.create(club=club, name="R", open_date=open_date, close_date=close_date)
    r.shops.add(shop)
    return r


def test_open_shops_dates(club, shop):
    rotate(club, shop, d(10), d(20))
    assert shop not in open_shops(club, d(9))
    assert shop in open_shops(club, d(10))
    assert shop in open_shops(club, d(20))
    assert shop not in open_shops(club, d(21))


def test_open_shops_no_close(club, shop):
    rotate(club, shop, d(10))
    assert shop not in open_shops(club, d(9))
    assert shop in open_shops(club, datetime.date(2099, 1, 1))


def test_open_shops_gap(club, shop):
    rotate(club, shop, d(1), d(5))
    rotate(club, shop, d(15), d(20))
    assert shop not in open_shops(club, d(10))


def test_open_shops_distinct(club, shop):
    rotate(club, shop, d(1), d(20))
    rotate(club, shop, d(5))
    assert list(open_shops(club, d(10))) == [shop]


def test_open_shops_other_club(club, other_club):
    other = Shop.objects.create(club=other_club, name="O")
    rotate(other_club, other, d(1))
    assert not open_shops(club, d(10)).exists()


def test_get_healing_potion_stock_returns_available_potion(club, shop):
    rotate(club, shop, d(10))
    potion = Item.objects.create(
        club=club, name="Healing Potion", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion, quantity=3)
    qs = get_healing_potion_stock(club, d(10))
    assert qs.count() == 1
    assert qs.first().item == potion


def test_get_healing_potion_stock_excludes_zero_quantity(club, shop):
    rotate(club, shop, d(10))
    potion = Item.objects.create(
        club=club, name="Healing Potion", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion, quantity=0)
    assert get_healing_potion_stock(club, d(10)).count() == 0


def test_get_healing_potion_stock_excludes_non_potion(club, shop):
    rotate(club, shop, d(10))
    weapon = Item.objects.create(club=club, name="Sword", value_cp=50, magic_type=MagicType.WEAPON)
    ShopStock.objects.create(shop=shop, item=weapon, quantity=3)
    assert get_healing_potion_stock(club, d(10)).count() == 0


def test_get_healing_potion_stock_only_open_shops(club, shop):
    potion = Item.objects.create(
        club=club, name="Healing Potion", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion, quantity=3)
    rotate(club, shop, d(1), d(5))
    assert get_healing_potion_stock(club, d(10)).count() == 0
    assert get_healing_potion_stock(club, d(3)).count() == 1


def test_get_healing_potion_stock_other_club(club, other_club):
    other = Shop.objects.create(club=other_club, name="O")
    rotate(other_club, other, d(10))
    potion = Item.objects.create(
        club=other_club, name="Healing Potion", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=other, item=potion, quantity=3)
    assert get_healing_potion_stock(club, d(10)).count() == 0


def test_has_healing_potions_true(club, shop):
    rotate(club, shop, d(10))
    potion = Item.objects.create(
        club=club, name="Healing Potion", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion, quantity=3)
    assert has_healing_potions(club, d(10)) is True


def test_has_healing_potions_false(club, shop):
    rotate(club, shop, d(10))
    assert has_healing_potions(club, d(10)) is False


def test_get_healing_potion_stock_orders_by_shop_street_position(club):
    potion = Item.objects.create(
        club=club, name="Healing Potion", value_cp=50, magic_type=MagicType.POTION
    )
    shop_a = Shop.objects.create(club=club, name="A Shop", keeper_name="Zara", street_position=1)
    shop_b = Shop.objects.create(club=club, name="B Shop", keeper_name="Aaron", street_position=0)
    rotate(club, shop_a, d(10))
    rotate(club, shop_b, d(10))
    ShopStock.objects.create(shop=shop_a, item=potion, quantity=3)
    ShopStock.objects.create(shop=shop_b, item=potion, quantity=3)
    rows = list(get_healing_potion_stock(club, d(10)))
    assert [row.shop for row in rows] == [shop_b, shop_a]
