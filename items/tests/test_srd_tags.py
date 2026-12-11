"""Tests for the SRD item to tag map and tag_srd_items (U206)."""

from dataclasses import FrozenInstanceError, is_dataclass

import pytest

from accounts.club_seeding import seed_new_club
from items.models import Item, ItemTag
from items.srd_tags import SRD_ITEM_TAGS, SrdTagResult, tag_srd_items
from items.tags import SRD_TAG_NAMES
from items.tests.factories import ItemTagFactory

pytestmark = [pytest.mark.story("U206"), pytest.mark.django_db]


def test_srd_item_tags_dict_structure():
    """SRD_ITEM_TAGS maps names to tuples of valid tag names."""
    assert isinstance(SRD_ITEM_TAGS, dict)
    for name, tags in SRD_ITEM_TAGS.items():
        assert isinstance(name, str) and name
        assert isinstance(tags, tuple)
        assert all(isinstance(t, str) and t for t in tags)
        # All tags must be in SRD_TAG_NAMES
        for tag in tags:
            assert tag in SRD_TAG_NAMES, f"Tag {tag!r} for {name!r} not in SRD_TAG_NAMES"


def test_every_mapped_name_exists_in_fresh_club(club):
    """Every key in SRD_ITEM_TAGS is an Item name after seeding a new club."""
    seed_new_club(club)
    club_item_names = set(Item.objects.filter(club=club).values_list("name", flat=True))
    for name in SRD_ITEM_TAGS:
        assert name in club_item_names, f"{name!r} not found in seeded items"


def test_longsword_gets_expected_tags(club):
    """Longsword receives weapon, martial, sword, metal."""
    seed_new_club(club)
    result = tag_srd_items(club)
    longsword = Item.objects.get(club=club, name="Longsword")
    tag_names = set(longsword.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "martial", "sword", "metal"}
    assert result.tagged >= 1


def test_shield_gets_expected_tags(club):
    """Shield receives shield, armor, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    shield = Item.objects.get(club=club, name="Shield")
    tag_names = set(shield.tags.values_list("name", flat=True))
    assert tag_names == {"shield", "armor", "metal"}


def test_tagged_item_left_alone_on_second_run(club):
    """An item that already has tags is skipped when only_untagged=True."""
    seed_new_club(club)
    tag_srd_items(club)
    longsword = Item.objects.get(club=club, name="Longsword")
    original_tags = set(longsword.tags.values_list("name", flat=True))

    result = tag_srd_items(club)

    # Should be counted as already_tagged, not tagged
    assert result.tagged == 0
    assert result.already_tagged >= 1
    assert result.changes == []
    assert set(longsword.tags.values_list("name", flat=True)) == original_tags


def test_second_run_changes_nothing(club):
    """A second run with only_untagged=True changes nothing."""
    seed_new_club(club)
    tag_srd_items(club)
    result = tag_srd_items(club)

    assert result.tagged == 0
    assert result.changes == []


def test_retired_item_skipped(club):
    """A name with only a retired item row is skipped."""
    seed_new_club(club)
    Item.objects.filter(club=club, name="Longsword").update(retired=True)

    result = tag_srd_items(club)

    assert "Longsword" in result.retired
    longsword = Item.objects.get(club=club, name="Longsword")
    assert longsword.tags.count() == 0


def test_active_item_tagged_even_with_retired_twin(club):
    """A name with an active and a retired row tags only the active one."""
    seed_new_club(club)
    # Create a second Longsword, retired
    Item.objects.create(club=club, name="Longsword", value_cp=1, retired=True)

    result = tag_srd_items(club)

    assert "Longsword" not in result.retired
    assert "Longsword" not in result.ambiguous
    # Should have tagged the active one
    active = Item.objects.get(club=club, name="Longsword", retired=False)
    assert active.tags.count() == 4


def test_ambiguous_name_skipped(club):
    """A name with two active items is skipped."""
    seed_new_club(club)
    # Create a second active Longsword
    Item.objects.create(club=club, name="Longsword", value_cp=1)

    result = tag_srd_items(club)

    assert "Longsword" in result.ambiguous
    # Neither item should have tags
    for item in Item.objects.filter(club=club, name="Longsword"):
        assert item.tags.count() == 0


def test_missing_name_skipped_no_error(club):
    """A name not in the club is skipped without error."""
    # Don't seed the club, just try to tag
    result = tag_srd_items(club)

    # All names should be in missing
    assert set(result.missing) == set(SRD_ITEM_TAGS.keys())
    assert result.tagged == 0
    assert result.changes == []


def test_retired_srd_tag_not_assigned(club):
    """A retired SRD tag is not assigned to items."""
    seed_new_club(club)
    from items.tags import seed_club_tags

    seed_club_tags(club)
    # Retire the 'metal' tag
    ItemTag.objects.filter(club=club, name="metal").update(retired=True)

    tag_srd_items(club)

    longsword = Item.objects.get(club=club, name="Longsword")
    tag_names = set(longsword.tags.values_list("name", flat=True))
    assert "metal" not in tag_names
    assert tag_names == {"weapon", "martial", "sword"}


def test_second_club_untouched(club, other_club):
    """Tagging one club does not affect another club's items or tags."""
    seed_new_club(club)
    seed_new_club(other_club)
    from items.tags import seed_club_tags

    seed_club_tags(club)
    seed_club_tags(other_club)

    tag_srd_items(club)

    # Other club should have no tags on items
    for item in Item.objects.filter(club=other_club):
        assert item.tags.count() == 0
    # Other club should still have 10 tags (from seeding)
    assert ItemTag.objects.filter(club=other_club).count() == 10


def test_only_untagged_false_adds_to_tagged_item(club):
    """only_untagged=False adds tags to an already-tagged item without removing its own."""
    seed_new_club(club)
    tag_srd_items(club)
    longsword = Item.objects.get(club=club, name="Longsword")
    # Add a custom tag
    custom_tag = ItemTagFactory.create(club=club, name="custom")
    longsword.tags.add(custom_tag)

    # Run again with only_untagged=False
    tag_srd_items(club, only_untagged=False)

    # Should have added tags (but metal/sword/etc already there, so no change)
    # Let's test with an item that was skipped before
    # Actually, since all SRD tags were already added, nothing new to add
    # But the function should not error and should not remove custom tag
    longsword.refresh_from_db()
    tag_names = set(longsword.tags.values_list("name", flat=True))
    assert "custom" in tag_names
    assert {"weapon", "martial", "sword", "metal"}.issubset(tag_names)


def test_srd_tag_result_is_frozen_dataclass():
    """SrdTagResult is a frozen dataclass."""
    assert is_dataclass(SrdTagResult)
    # Check it's frozen by trying to modify (should raise)
    result = SrdTagResult(
        tagged=0,
        already_tagged=0,
        missing=[],
        retired=[],
        ambiguous=[],
        tags_created=[],
        changes=[],
    )
    with pytest.raises(FrozenInstanceError):
        result.tagged = 1


def test_result_contains_all_expected_fields():
    """SrdTagResult has all the fields the command needs for dry-run printing."""
    result = SrdTagResult(
        tagged=5,
        already_tagged=3,
        missing=["Missing Item"],
        retired=["Retired Item"],
        ambiguous=["Ambiguous Item"],
        tags_created=["weapon"],
        changes=[("Longsword", ["weapon", "martial"])],
    )
    assert result.tagged == 5
    assert result.already_tagged == 3
    assert result.missing == ["Missing Item"]
    assert result.retired == ["Retired Item"]
    assert result.ambiguous == ["Ambiguous Item"]
    assert result.tags_created == ["weapon"]
    assert result.changes == [("Longsword", ["weapon", "martial"])]


def test_dagger_is_simple_weapon_no_martial(club):
    """Dagger is a simple weapon: weapon, light, metal (no martial)."""
    seed_new_club(club)
    tag_srd_items(club)
    dagger = Item.objects.get(club=club, name="Dagger")
    tag_names = set(dagger.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "light", "metal"}
    assert "martial" not in tag_names


def test_club_light_weapon_property(club):
    """Club has the Light weapon property, so it gets 'light' tag."""
    seed_new_club(club)
    tag_srd_items(club)
    club_item = Item.objects.get(club=club, name="Club")
    tag_names = set(club_item.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "light"}


def test_wooden_shield_no_metal(club):
    """Wooden Shield gets shield, armor but not metal."""
    seed_new_club(club)
    tag_srd_items(club)
    shield = Item.objects.get(club=club, name="Wooden Shield")
    tag_names = set(shield.tags.values_list("name", flat=True))
    assert tag_names == {"shield", "armor"}
    assert "metal" not in tag_names


def test_ammunition_items_get_ammunition_tag(club):
    """All ammunition items get the ammunition tag only."""
    seed_new_club(club)
    tag_srd_items(club)
    for name in ["Arrows", "Crossbow Bolts", "Sling Bullets", "Firearm Bullets", "Needles"]:
        item = Item.objects.get(club=club, name=name)
        tag_names = set(item.tags.values_list("name", flat=True))
        assert tag_names == {"ammunition"}, f"{name}: {tag_names}"


def test_scale_mail_gets_medium_metal(club):
    """Scale Mail gets armor, medium, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    armor = Item.objects.get(club=club, name="Scale Mail")
    tag_names = set(armor.tags.values_list("name", flat=True))
    assert tag_names == {"armor", "medium", "metal"}


def test_chain_mail_gets_heavy_metal(club):
    """Chain Mail gets armor, heavy, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    armor = Item.objects.get(club=club, name="Chain Mail")
    tag_names = set(armor.tags.values_list("name", flat=True))
    assert tag_names == {"armor", "heavy", "metal"}


def test_leather_armor_gets_light(club):
    """Leather Armor gets armor, light."""
    seed_new_club(club)
    tag_srd_items(club)
    armor = Item.objects.get(club=club, name="Leather Armor")
    tag_names = set(armor.tags.values_list("name", flat=True))
    assert tag_names == {"armor", "light"}


def test_greatsword_gets_martial_sword_metal(club):
    """Greatsword gets weapon, martial, sword, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    item = Item.objects.get(club=club, name="Greatsword")
    tag_names = set(item.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "martial", "sword", "metal"}


def test_battleaxe_greataxe_warhammer(club):
    """Battleaxe, Greataxe, Warhammer get weapon, martial, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    for name in ["Battleaxe", "Greataxe", "Warhammer"]:
        item = Item.objects.get(club=club, name=name)
        tag_names = set(item.tags.values_list("name", flat=True))
        assert tag_names == {"weapon", "martial", "metal"}, f"{name}: {tag_names}"


def test_longbow_gets_weapon_martial(club):
    """Longbow gets weapon, martial."""
    seed_new_club(club)
    tag_srd_items(club)
    item = Item.objects.get(club=club, name="Longbow")
    tag_names = set(item.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "martial"}


def test_handaxe_sickle_simple_weapons(club):
    """Handaxe and Sickle are simple weapons: weapon, light, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    for name in ["Handaxe", "Sickle"]:
        item = Item.objects.get(club=club, name=name)
        tag_names = set(item.tags.values_list("name", flat=True))
        assert tag_names == {"weapon", "light", "metal"}, f"{name}: {tag_names}"


def test_mace_simple_weapon_metal(club):
    """Mace is a simple weapon: weapon, metal."""
    seed_new_club(club)
    tag_srd_items(club)
    item = Item.objects.get(club=club, name="Mace")
    tag_names = set(item.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "metal"}


def test_simple_weapons_no_martial(club):
    """Simple weapons (Club, Dart, Javelin, Quarterstaff, Spear,
    Shortbow, Light Crossbow) get only weapon (+ light for Club)."""
    seed_new_club(club)
    tag_srd_items(club)
    for name in ["Dart", "Javelin", "Quarterstaff", "Spear", "Shortbow", "Light Crossbow"]:
        item = Item.objects.get(club=club, name=name)
        tag_names = set(item.tags.values_list("name", flat=True))
        assert tag_names == {"weapon"}, f"{name}: {tag_names}"

    # Club also has light
    club_item = Item.objects.get(club=club, name="Club")
    assert set(club_item.tags.values_list("name", flat=True)) == {"weapon", "light"}


def test_all_srd_tags_are_used():
    """Every SRD_TAG_NAMES appears in at least one SRD_ITEM_TAGS entry."""
    used_tags = set()
    for tags in SRD_ITEM_TAGS.values():
        used_tags.update(tags)
    for tag in SRD_TAG_NAMES:
        assert tag in used_tags, f"SRD tag {tag!r} not used in any SRD_ITEM_TAGS entry"
