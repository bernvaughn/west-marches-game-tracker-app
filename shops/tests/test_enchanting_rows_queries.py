"""_enchanting_rows batches its enchanting work (U982)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from items.models import Item
from items.tests.factories import ItemTagFactory, make_enchantment
from shops.models import ShopEnchantment
from shops.views.browse import _enchanting_rows

pytestmark = [pytest.mark.story("U982"), pytest.mark.django_db]


def _count(shop):
    with CaptureQueriesContext(connection) as ctx:
        rows = _enchanting_rows(shop)
    return len(ctx), rows


def _lines(club, shop, n, start=0):
    for i in range(start, start + n):
        tag = ItemTagFactory.create(club=club, name=f"t{i}")
        e = make_enchantment(club, name_pattern=f"{{base}} +{i}", require_any=[tag])
        ShopEnchantment.objects.create(shop=shop, enchantment=e, quantity=1)


def test_no_line_runs_one_query(club, shop):
    count, rows = _count(shop)
    assert (count, rows) == (1, [])


def test_query_count_does_not_grow_with_lines(club, shop):
    _lines(club, shop, 2)
    two, _ = _count(shop)
    _lines(club, shop, 6, start=2)
    eight, rows = _count(shop)
    assert len(rows) == 8
    assert eight == two


def test_price_unit_text(club, shop):
    tag_s = ItemTagFactory.create(club=club, name="stk")
    tag_m = ItemTagFactory.create(club=club, name="mix")
    tag_u = ItemTagFactory.create(club=club, name="uns")
    Item.objects.create(
        club=club, name="Arrows", value_cp=1, is_stacked=True, unit_name="x"
    ).tags.set([tag_s, tag_m])
    Item.objects.create(club=club, name="Sword", value_cp=1).tags.set([tag_m, tag_u])
    for name, tag in (("s", tag_s), ("m", tag_m), ("u", tag_u)):
        e = make_enchantment(club, name_pattern=f"{{base}} {name}", require_all=[tag])
        ShopEnchantment.objects.create(shop=shop, enchantment=e, quantity=1)
    _, rows = _count(shop)
    units = {r.enchantment.name_pattern[-1]: r.price_unit for r in rows}
    assert units == {"s": "per unit", "m": "mixed", "u": ""}
