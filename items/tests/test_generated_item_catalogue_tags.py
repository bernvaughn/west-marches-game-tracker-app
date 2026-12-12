"""Tests for generated items in catalogue and tag filter (U212)."""

import pytest
from django.urls import reverse

from items.models import Item, ItemTag
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db]


def _index_url(club):
    return reverse("items:index", args=[club.slug])


def test_generated_item_listed_in_catalogue(login, club, game_master):
    """Generated items appear in the catalogue list."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    resp = login(game_master).get(_index_url(club))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content


def test_generated_item_tag_filter_added_tags(login, club, game_master):
    """Tag filter finds generated items by tags added by enchantment."""
    base = Item.objects.create(club=club, name="Plate Armor", value_cp=1500)
    mithral_tag = ItemTag.objects.create(club=club, name="mithral")
    enchantment = make_enchantment(club, tags_added=[mithral_tag])
    gen = make_generated_item(base, enchantment)
    assert mithral_tag in gen.tags.all()

    resp = login(game_master).get(f"{_index_url(club)}?tag={mithral_tag.pk}")
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content


def test_generated_item_tag_filter_removed_tags(login, club, game_master):
    """Tag filter does not find generated items by tags removed by enchantment."""
    metal_tag = ItemTag.objects.create(club=club, name="metal")
    base = Item.objects.create(club=club, name="Plate Armor", value_cp=1500)
    base.tags.set([metal_tag])
    enchantment = make_enchantment(club, tags_removed=[metal_tag])
    gen = make_generated_item(base, enchantment)
    assert metal_tag not in gen.tags.all()

    resp = login(game_master).get(f"{_index_url(club)}?tag={metal_tag.pk}")
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name not in content


def test_generated_item_tag_filter_base_tags_remain(login, club, game_master):
    """Tag filter finds generated items by base tags that weren't removed."""
    armor_tag = ItemTag.objects.create(club=club, name="armor")
    base = Item.objects.create(club=club, name="Plate Armor", value_cp=1500)
    base.tags.set([armor_tag])
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)
    assert armor_tag in gen.tags.all()

    resp = login(game_master).get(f"{_index_url(club)}?tag={armor_tag.pk}")
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content


def test_generated_item_search_by_merged_traits(login, club, game_master):
    """Catalogue search (q param) finds generated items by merged traits."""
    base = Item.objects.create(club=club, name="Sword", value_cp=100, traits="Sharp")
    enchantment = make_enchantment(club, traits="Magical")
    gen = make_generated_item(base, enchantment)
    # Merged traits should contain both
    assert "Sharp" in gen.traits
    assert "Magical" in gen.traits

    resp = login(game_master).get(f"{_index_url(club)}?q=Magical")
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content


def test_second_club_generated_item_not_in_catalogue(login, club, game_master, other_club):
    """Generated items from other club are not in catalogue."""
    base = Item.objects.create(club=other_club, name="Other Sword", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    resp = login(game_master).get(_index_url(club))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name not in content
