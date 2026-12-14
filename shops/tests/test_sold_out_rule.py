import pytest

from items.models import Item
from items.tests.factories import make_enchantment
from shops.models import Shop, ShopEnchantment, ShopStock
from shops.services import is_sold_out, sold_out_shop_ids

pytestmark = [pytest.mark.django_db, pytest.mark.story("U187")]


def make_line(shop, flat_cp=100, retired=False, **kw):
    enchantment = make_enchantment(
        shop.club, name_pattern=f"{{base}} e{flat_cp}", flat_cp=flat_cp, retired=retired
    )
    return ShopEnchantment.objects.create(shop=shop, enchantment=enchantment, **kw)


# --- Pure function tests for is_sold_out ---


def test_is_sold_out_all_zero():
    assert is_sold_out([0]) is True
    assert is_sold_out([0, 0]) is True
    assert is_sold_out([0, 0, 0]) is True


def test_is_sold_out_mixed_zero_and_positive():
    assert is_sold_out([0, 3]) is False
    assert is_sold_out([5, 0]) is False
    assert is_sold_out([0, 1, 0]) is False


def test_is_sold_out_any_none():
    assert is_sold_out([0, None]) is False
    assert is_sold_out([None]) is False
    assert is_sold_out([None, None]) is False
    assert is_sold_out([0, None, 0]) is False


def test_is_sold_out_empty():
    assert is_sold_out([]) is False


def test_is_sold_out_accepts_generator():
    # The function should accept any iterable
    assert is_sold_out(x for x in [0, 0]) is True
    assert is_sold_out(x for x in [0, 1]) is False
    assert is_sold_out(x for x in []) is False


# --- Database tests for sold_out_shop_ids ---


def make_shop_with_stock(club, name, items_data):
    """Create a shop with the given stock.
    items_data: list of (item_name, quantity, retired) tuples.
    """
    shop = Shop.objects.create(club=club, name=name)
    for item_name, quantity, retired in items_data:
        item = Item.objects.create(club=club, name=item_name, value_cp=100, retired=retired)
        ShopStock.objects.create(shop=shop, item=item, quantity=quantity)
    return shop


def test_sold_out_shop_ids_all_zero(club, django_assert_num_queries):
    """Shop with all live rows at 0 is sold out."""
    shop = make_shop_with_stock(club, "AllZero", [("A", 0, False), ("B", 0, False)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}


def test_sold_out_shop_ids_mixed_zero_and_positive(club, django_assert_num_queries):
    """Shop with any positive quantity is not sold out."""
    shop = make_shop_with_stock(club, "Mixed", [("A", 0, False), ("B", 5, False)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


def test_sold_out_shop_ids_any_none_quantity(club, django_assert_num_queries):
    """Shop with any None (unlimited) quantity is not sold out."""
    shop = make_shop_with_stock(club, "HasNone", [("A", 0, False), ("B", None, False)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


def test_sold_out_shop_ids_no_live_rows(club, django_assert_num_queries):
    """Shop with no live rows is not sold out."""
    shop = Shop.objects.create(club=club, name="NoRows")
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


def test_sold_out_shop_ids_retired_only(club, django_assert_num_queries):
    """Shop with only retired rows at 0 is not sold out (retired ignored)."""
    shop = make_shop_with_stock(club, "RetiredOnly", [("A", 0, True), ("B", 0, True)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


def test_sold_out_shop_ids_retired_zero_plus_live_zero(club, django_assert_num_queries):
    """Retired zero row + live zero row -> sold out (live row at 0, retired ignored)."""
    shop = make_shop_with_stock(club, "RetiredZeroPlusLiveZero", [("A", 0, True), ("B", 0, False)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}


def test_sold_out_shop_ids_retired_zero_plus_live_positive(club, django_assert_num_queries):
    """Retired zero row + live positive row -> not sold out."""
    shop = make_shop_with_stock(club, "RetiredZeroPlusLivePos", [("A", 0, True), ("B", 3, False)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


def test_sold_out_shop_ids_retired_positive_does_not_rescue(club, django_assert_num_queries):
    """Retired row with qty > 0 does not rescue an all-zero live shop."""
    shop = make_shop_with_stock(club, "RetiredPosLiveZero", [("A", 5, True), ("B", 0, False)])
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}


def test_sold_out_shop_ids_empty_input_zero_queries(club, django_assert_num_queries):
    """Empty input returns empty set with zero queries."""
    with django_assert_num_queries(0):
        result = sold_out_shop_ids([])
    assert result == set()


def test_sold_out_shop_ids_multiple_shops_one_query(club, django_assert_num_queries):
    """Multiple shops use exactly one query."""
    sold_out_shop = make_shop_with_stock(club, "SoldOut", [("A", 0, False), ("B", 0, False)])
    mixed_shop = make_shop_with_stock(club, "Mixed", [("A", 0, False), ("B", 3, False)])
    none_shop = make_shop_with_stock(club, "HasNone", [("A", 0, False), ("B", None, False)])
    no_rows_shop = Shop.objects.create(club=club, name="NoRows")
    retired_only_shop = make_shop_with_stock(club, "RetiredOnly", [("A", 0, True)])

    shops = [sold_out_shop, mixed_shop, none_shop, no_rows_shop, retired_only_shop]
    with django_assert_num_queries(1):
        result = sold_out_shop_ids(shops)
    assert result == {sold_out_shop.pk}


def test_sold_out_shop_ids_six_shops_one_query(club, django_assert_num_queries):
    """~6 shops with several rows each still use exactly one query."""
    shops = []
    for i in range(6):
        items = [
            (f"Item{i}A", 0, False),
            (f"Item{i}B", 0, False),
            (f"Item{i}C", 0, False),
        ]
        shops.append(make_shop_with_stock(club, f"Shop{i}", items))

    with django_assert_num_queries(1):
        result = sold_out_shop_ids(shops)
    assert len(result) == 6
    assert result == {s.pk for s in shops}


# --- Enchantment lines count with stock rows (U220) ---


@pytest.mark.story("U220")
def test_sold_out_stock_zero_plus_line_zero(club, django_assert_num_queries):
    """Live stock all 0 plus a live line at 0 -> sold out."""
    shop = make_shop_with_stock(club, "StockZero", [("A", 0, False)])
    make_line(shop, quantity=0)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}


@pytest.mark.story("U220")
def test_sold_out_stock_zero_plus_unlimited_line(club, django_assert_num_queries):
    """Live stock all 0 plus an unlimited line -> not sold out."""
    shop = make_shop_with_stock(club, "StockZeroLineNone", [("A", 0, False)])
    make_line(shop, quantity=None)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


@pytest.mark.story("U220")
def test_sold_out_enchanter_lines_all_zero(club, django_assert_num_queries):
    """A shop with only lines, all at 0, is sold out."""
    shop = Shop.objects.create(club=club, name="Enchanter")
    make_line(shop, flat_cp=100, quantity=0)
    make_line(shop, flat_cp=200, quantity=0)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}


@pytest.mark.story("U220")
def test_sold_out_enchanter_only_unlimited_lines(club, django_assert_num_queries):
    """An enchanter with only unlimited lines is never sold out."""
    shop = Shop.objects.create(club=club, name="UnlimitedEnchanter")
    make_line(shop, flat_cp=100, quantity=None)
    make_line(shop, flat_cp=200, quantity=None)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


@pytest.mark.story("U220")
def test_sold_out_enchanter_line_quantity_left(club, django_assert_num_queries):
    """An enchanter with a line that still has quantity is not sold out."""
    shop = Shop.objects.create(club=club, name="EnchanterLeft")
    make_line(shop, flat_cp=100, quantity=0)
    make_line(shop, flat_cp=200, quantity=4)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


@pytest.mark.story("U220")
def test_sold_out_retired_line_does_not_rescue(club, django_assert_num_queries):
    """A retired-enchantment line with quantity left does not rescue an all-zero shop."""
    shop = make_shop_with_stock(club, "RetiredLineLiveZero", [("A", 0, False)])
    make_line(shop, quantity=5, retired=True)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}


@pytest.mark.story("U220")
def test_sold_out_retired_only_lines(club, django_assert_num_queries):
    """A shop with only retired lines and no live rows is not sold out."""
    shop = Shop.objects.create(club=club, name="RetiredLinesOnly")
    make_line(shop, quantity=0, retired=True)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == set()


@pytest.mark.story("U220")
def test_sold_out_other_club_lines_do_not_count(club, other_club, django_assert_num_queries):
    """Lines of another club's shop do not affect this club's result."""
    shop = make_shop_with_stock(club, "AllZero", [("A", 0, False)])
    foreign = Shop.objects.create(club=other_club, name="Foreign")
    make_line(foreign, quantity=9)
    with django_assert_num_queries(1):
        result = sold_out_shop_ids([shop])
    assert result == {shop.pk}
