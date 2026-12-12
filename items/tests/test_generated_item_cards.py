"""Tests for generated items in printed cards and loot cards (U212)."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db]


def _loot_cards_picker_url(club):
    return reverse("items:loot_cards_picker", args=[club.slug])


def _loot_cards_print_url(club):
    return reverse("items:loot_cards_print", args=[club.slug])


def test_loot_cards_picker_shows_generated_items(login, club, game_master):
    """Loot cards picker lists generated items."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    resp = login(game_master).get(_loot_cards_picker_url(club))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content


def test_loot_cards_print_shows_merged_traits_details(login, club, game_master):
    """Loot cards print view shows merged traits and details from base+enchantment."""
    base = Item.objects.create(
        club=club,
        name="Longsword",
        value_cp=1500,
        description="A fine blade.",
        traits="Versatile",
        details="Made of steel.",
    )
    enchantment = make_enchantment(
        club,
        name_pattern="{base} +1",
        description="It glows.",
        traits="Magical",
        gm_details="Cursed",
    )
    gen = make_generated_item(base, enchantment)

    # Merged fields
    assert "A fine blade.\n\nIt glows." == gen.description
    assert "Versatile\n\nMagical" == gen.traits
    assert "Cursed" in gen.gm_details

    # Print cards
    resp = login(game_master).get(
        f"{_loot_cards_print_url(club)}?qty_{gen.pk}=1"
    )
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content
    assert "Versatile" in content
    assert "Magical" in content
    # Description should be merged
    assert "A fine blade" in content
    assert "It glows" in content


def test_loot_cards_print_stacked_generated_item(login, club, game_master):
    """Loot cards print works for stacked generated items (e.g., arrows +1)."""
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
    )
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=5)
    gen = make_generated_item(base, enchantment)

    assert gen.is_stacked
    assert gen.unit_name == "arrow"
    assert gen.value_units == 20
    assert gen.value_cp == 200  # 100 + 5*20

    resp = login(game_master).get(
        f"{_loot_cards_print_url(club)}?qty_{gen.pk}=1"
    )
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content
    assert "arrow" in content


def test_loot_cards_character_card_shows_generated_item(
    login, club, game_master, character
):
    """Character card (U44 style) shows generated item with merged traits."""
    # This tests that the character sheet/item card rendering works
    # with generated items - similar to player_characters/tests/characters/test_u44_cards.py
    from player_characters.item_cards import build_cards

    base = Item.objects.create(
        club=club,
        name="Longsword",
        value_cp=1500,
        description="A fine blade.",
        traits="Versatile",
    )
    enchantment = make_enchantment(
        club,
        name_pattern="{base} +1",
        description="It glows.",
        traits="Magical",
    )
    gen = make_generated_item(base, enchantment)

    cards = build_cards([(gen, 1)], copies="item")
    assert len(cards) == 1
    card = cards[0]
    assert card.item.name == gen.name
    # Card item should have merged traits
    assert "Versatile" in card.item.traits
    assert "Magical" in card.item.traits
    # Card item should have merged description
    assert "A fine blade" in card.item.description
    assert "It glows" in card.item.description


def test_second_club_generated_item_not_in_picker(login, club, game_master, other_club):
    """Generated items from other club are not in loot cards picker."""
    base = Item.objects.create(club=other_club, name="Other Sword", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    resp = login(game_master).get(_loot_cards_picker_url(club))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name not in content