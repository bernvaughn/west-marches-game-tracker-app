"""Tests for weight and value of stacked generated items (U212)."""

import pytest

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from items.weights import format_item_weight, item_weight_total, weight_per_unit_key

pytestmark = [pytest.mark.django_db]


def test_generated_stacked_item_value_per_unit():
    """Generated stacked item value_cp = base.value_cp + flat_cp * base.value_units."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club", slug="test-club")
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)

    assert gen.value_cp == 200
    assert gen.value_units == 20
    assert gen.unit_name == "arrow"
    assert gen.is_stacked


def test_generated_stacked_item_weight_per_unit():
    """Generated stacked item weight is base weight per unit."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 2", slug="test-club-2")
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=50,  # 0.5 lb per 20 arrows
        weight_units=20,
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)

    # Weight fields copied from base
    assert gen.weight_hundredth_lb == 50
    assert gen.weight_units == 20
    # weight_per_unit_key should be the same as base
    assert weight_per_unit_key(gen) == weight_per_unit_key(base)


def test_generated_stacked_item_weight_display():
    """Weight display for generated stacked item shows per-unit rate."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 3", slug="test-club-3")
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=50,  # 0.5 lb per 20 arrows
        weight_units=20,
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)

    # Format should show per-unit (per 20 arrows) rate
    display = format_item_weight(gen)
    assert "0.5" in display or "0.50" in display
    assert "arrow" in display or "per" in display


def test_generated_non_stacked_item_weight():
    """Generated non-stacked item weight equals base weight."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 4", slug="test-club-4")
    base = Item.objects.create(
        club=club,
        name="Longsword",
        value_cp=1500,
        weight_hundredth_lb=300,  # 3.0 lb
        weight_units=1,
    )
    enchantment = make_enchantment(club, flat_cp=100)
    gen = make_generated_item(base, enchantment)

    assert gen.weight_hundredth_lb == 300
    assert gen.weight_units == 1
    assert not gen.is_stacked


def test_weight_total_for_quantity():
    """Weight total for multiple units of generated stacked item."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 5", slug="test-club-5")
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=50,  # 0.5 lb per 20 arrows
        weight_units=20,
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)

    # 40 arrows = 2 bundles = 1.0 lb
    total = item_weight_total(gen, 40)
    assert total == 100  # hundredths of lb

    # 60 arrows = 3 bundles = 1.5 lb
    total = item_weight_total(gen, 60)
    assert total == 150


def test_sell_value_generated_stacked():
    """Sell value for generated stacked item is correct."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 6", slug="test-club-6")
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)

    # Sell value for 20 arrows = 200 cp = 2 gp
    # Sell value for 40 arrows = 400 cp = 4 gp
    # (using the standard sell price calculation: value_cp * qty / value_units)
    sell_20 = gen.value_cp * 20 // gen.value_units
    assert sell_20 == 200

    sell_40 = gen.value_cp * 40 // gen.value_units
    assert sell_40 == 400
