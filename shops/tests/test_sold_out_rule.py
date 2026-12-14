import pytest

from items.models import Item
from items.tests.factories import make_enchantment
from shops.models import Shop, ShopEnchantment, ShopStock
from shops.services import is_sold_out, sold_out_shop_ids

pytestmark = [pytest.mark.django_db, pytest.mark.story("U187")]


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


# --- Enchantment lines count with stock (U220) ---


def add_line(club, shop, quantity, retired=False, name="+1"):
    ench = make_enchantment(club, name_pattern="{base} " + name, flat_cp=100)
    if retired:
        ench.retired = True
        ench.save()
    return ShopEnchantment.objects.create(shop=shop, enchantment=ench, quantity=quantity)


@pytest.mark.story("U220")
def test_sold_out_stock_and_line_all_zero(club, django_assert_num_queries):
    shop = make_shop_with_stock(club, "Both", [("A", 0, False)])
    add_line(club, shop, 0)
    with django_assert_num_queries(1):
        assert sold_out_shop_ids([shop]) == {shop.pk}


@pytest.mark.story("U220")
def test_unlimited_line_keeps_shop_open(club):
    shop = make_shop_with_stock(club, "Open", [("A", 0, False)])
    add_line(club, shop, None)
    assert sold_out_shop_ids([shop]) == set()


@pytest.mark.story("U220")
def test_enchanter_lines_all_zero_is_sold_out(club):
    shop = Shop.objects.create(club=club, name="Enchanter")
    add_line(club, shop, 0, name="+1")
    add_line(club, shop, 0, name="+2")
    assert sold_out_shop_ids([shop]) == {shop.pk}


@pytest.mark.story("U220")
def test_enchanter_unlimited_or_remaining_is_open(club):
    unlimited = Shop.objects.create(club=club, name="Unlimited")
    add_line(club, unlimited, None, name="+3")
    left = Shop.objects.create(club=club, name="Left")
    add_line(club, left, 0, name="+1")
    add_line(club, left, 3, name="+2")
    assert sold_out_shop_ids([unlimited, left]) == set()


@pytest.mark.story("U220")
def test_retired_line_does_not_rescue_or_count(club):
    shop = make_shop_with_stock(club, "Zero", [("A", 0, False)])
    add_line(club, shop, 5, retired=True)
    only_retired = Shop.objects.create(club=club, name="OnlyRetired")
    add_line(club, only_retired, 0, retired=True, name="+2")
    assert sold_out_shop_ids([shop, only_retired]) == {shop.pk}


@pytest.mark.story("U220")
def test_lines_of_another_club_do_not_leak(club, other_club):
    shop = make_shop_with_stock(club, "Mine", [("A", 0, False)])
    other = Shop.objects.create(club=other_club, name="Theirs")
    add_line(other_club, other, None)
    assert sold_out_shop_ids([shop]) == {shop.pk}
