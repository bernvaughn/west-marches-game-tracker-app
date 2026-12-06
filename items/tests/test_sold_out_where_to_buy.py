"""Regression tests for where-to-buy and healing potion stock excluding quantity 0 (U187, U73)."""

from datetime import date

import pytest

from items.availability import _open_stock, available_item_ids, where_to_buy
from items.magic_types import MagicType
from items.models import Item
from shops.models import Rotation, Shop, ShopStock
from shops.services import get_healing_potion_stock

pytestmark = [pytest.mark.story("U187"), pytest.mark.story("U73"), pytest.mark.django_db]

TODAY = date(2026, 11, 12)


def make_shop(club, name="Lantern", open_=True, **kw):
    shop = Shop.objects.create(club=club, name=name, sell_percent=kw.pop("sell_percent", 100), **kw)
    if open_:
        Rotation.objects.create(club=club, name=f"R-{name}", open_date=date(2000, 1, 1)).shops.add(
            shop
        )
    return shop


# --- _open_stock excludes quantity 0 ---


def test_open_stock_excludes_quantity_zero(club, item):
    """_open_stock omits a quantity-0 row, keeps quantity>0 and quantity None rows."""
    shop = make_shop(club)
    # Quantity 0 - should be excluded
    ShopStock.objects.create(shop=shop, item=item, quantity=0)
    # Quantity > 0 - should be included
    item2 = Item.objects.create(club=club, name="Potion", value_cp=50)
    ShopStock.objects.create(shop=shop, item=item2, quantity=3)
    # Quantity None (unlimited) - should be included
    item3 = Item.objects.create(club=club, name="Arrow", value_cp=1)
    ShopStock.objects.create(shop=shop, item=item3, quantity=None)

    rows = _open_stock(club, TODAY)
    item_ids = set(rows.values_list("item_id", flat=True))
    assert item.pk not in item_ids  # quantity 0 excluded
    assert item2.pk in item_ids  # quantity 3 included
    assert item3.pk in item_ids  # unlimited included


# --- where_to_buy excludes sold-out items ---


def test_where_to_buy_excludes_sold_out_item(club, player, item):
    """where_to_buy excludes a sold-out item but offers it from a stocked shop."""
    sold_out_shop = make_shop(club, name="Empty")
    ShopStock.objects.create(shop=sold_out_shop, item=item, quantity=0)
    stocked_shop = make_shop(club, name="Full")
    ShopStock.objects.create(shop=stocked_shop, item=item, quantity=5)

    result = where_to_buy(club, item, TODAY, player)
    # Sold-out shop should be excluded
    shop_names = [s.shop.name for s in result.shops]
    assert "Empty" not in shop_names
    # Stocked shop should be included
    assert "Full" in shop_names
    assert len(result.shops) == 1
    assert result.shops[0].quantity == 5


def test_where_to_buy_offers_item_from_stocked_shop(club, player, item):
    """where_to_buy offers the item from a shop that has stock."""
    stocked_shop = make_shop(club, name="Full")
    ShopStock.objects.create(shop=stocked_shop, item=item, quantity=5)

    result = where_to_buy(club, item, TODAY, player)
    assert len(result.shops) == 1
    assert result.shops[0].shop == stocked_shop
    assert result.shops[0].quantity == 5


# --- available_item_ids excludes items at 0 everywhere ---


def test_available_item_ids_excludes_item_at_zero_everywhere(club, item):
    """available_item_ids excludes an item that is 0 in all open shops."""
    shop = make_shop(club)
    ShopStock.objects.create(shop=shop, item=item, quantity=0)
    assert item.pk not in available_item_ids(club, TODAY)


def test_available_item_ids_includes_item_when_restocked(club, item):
    """available_item_ids includes an item once a row is restocked."""
    shop = make_shop(club)
    stock = ShopStock.objects.create(shop=shop, item=item, quantity=0)
    assert item.pk not in available_item_ids(club, TODAY)
    stock.quantity = 2
    stock.save()
    assert item.pk in available_item_ids(club, TODAY)


def test_available_item_ids_includes_unlimited_stock(club):
    """available_item_ids includes an item with unlimited (None) stock."""
    shop = make_shop(club)
    item = Item.objects.create(club=club, name="Unlimited", value_cp=10)
    ShopStock.objects.create(shop=shop, item=item, quantity=None)
    assert item.pk in available_item_ids(club, TODAY)


# --- get_healing_potion_stock excludes quantity 0 (mixed rows) ---


def test_get_healing_potion_stock_mixed_rows_excludes_zero_includes_positive(club):
    """Mixed rows (potion at 0 and a second potion at 3) return only the second."""
    shop = make_shop(club)
    # First healing potion at quantity 0
    potion_zero = Item.objects.create(
        club=club, name="Healing Potion (Zero)", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion_zero, quantity=0)
    # Second healing potion at quantity 3
    potion_stocked = Item.objects.create(
        club=club, name="Healing Potion (Stocked)", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion_stocked, quantity=3)

    qs = get_healing_potion_stock(club, TODAY)
    assert qs.count() == 1
    assert qs.first().item == potion_stocked
    assert qs.first().quantity == 3


def test_get_healing_potion_stock_zero_in_multiple_shops(club):
    """When multiple shops have potions at 0 and one has stock, only stocked one returned."""
    shop_a = make_shop(club, name="Shop A")
    shop_b = make_shop(club, name="Shop B")
    # Shop A: potion at 0
    potion_a = Item.objects.create(
        club=club, name="Healing Potion A", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop_a, item=potion_a, quantity=0)
    # Shop B: potion at 3
    potion_b = Item.objects.create(
        club=club, name="Healing Potion B", value_cp=50, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop_b, item=potion_b, quantity=3)

    qs = get_healing_potion_stock(club, TODAY)
    assert qs.count() == 1
    assert qs.first().shop == shop_b
    assert qs.first().item == potion_b
