"""Pure-Python checks for the 2024 background kit data (SRD 5.2.1 page 83)."""

import pytest

from character_options.defaults import DEFAULT_BACKGROUNDS
from items.seed_names import VARIANT_RENAMES
from items.seed_weights import NO_SRD_WEIGHT, STACKED_SEED_WEIGHTS, STARTING_EQUIPMENT_WEIGHTS
from shops.gear import GENERAL_STORE_GEAR
from starting_equipment.kits_2024_backgrounds import (
    BACKGROUND_EQUIPMENT_2024,
    BACKGROUNDS_WITHOUT_SRD_KIT,
    OPTION_B_CP,
    SRD_KIT_BACKGROUNDS,
)
from starting_equipment.seeding import BACKGROUND_EQUIPMENT, CLASS_EQUIPMENT

pytestmark = pytest.mark.story("U368")

SRD_KITS = {
    "Acolyte": (
        800,
        [
            ("Calligrapher's Supplies (Artisan's Tools)", 1, False, ""),
            ("Prayers (Book)", 1, False, ""),
            ("Amulet (Holy Symbol)", 1, False, ""),
            ("Parchment (one sheet)", 10, False, ""),
            ("Robe", 1, False, ""),
        ],
    ),
    "Criminal": (
        1600,
        [
            ("Dagger", 2, False, ""),
            ("Thieves' Tools", 1, False, ""),
            ("Crowbar", 1, False, ""),
            ("Pouch", 2, False, ""),
            ("Traveler's Clothes", 1, False, ""),
        ],
    ),
    "Sage": (
        800,
        [
            ("Quarterstaff", 1, False, ""),
            ("Calligrapher's Supplies (Artisan's Tools)", 1, False, ""),
            ("History (Book)", 1, False, ""),
            ("Parchment (one sheet)", 8, False, ""),
            ("Robe", 1, False, ""),
        ],
    ),
    "Soldier": (
        1400,
        [
            ("Spear", 1, False, ""),
            ("Shortbow", 1, False, ""),
            ("Arrows", 20, False, ""),
            ("Dice (Gaming Set)", 1, True, "gaming_set"),
            ("Playing Cards (Gaming Set)", 1, True, "gaming_set"),
            ("Dragonchess (Gaming Set)", 1, True, "gaming_set"),
            ("Three-Dragon Ante (Gaming Set)", 1, True, "gaming_set"),
            ("Healer's Kit", 1, False, ""),
            ("Quiver", 1, False, ""),
            ("Traveler's Clothes", 1, False, ""),
        ],
    ),
}


def _all_items():
    for bg in BACKGROUND_EQUIPMENT_2024.values():
        yield from bg["items"]


def test_every_default_background_has_an_entry():
    assert set(BACKGROUND_EQUIPMENT_2024) == set(DEFAULT_BACKGROUNDS)
    assert not set(SRD_KIT_BACKGROUNDS) & set(BACKGROUNDS_WITHOUT_SRD_KIT)
    assert set(SRD_KIT_BACKGROUNDS) | set(BACKGROUNDS_WITHOUT_SRD_KIT) == set(DEFAULT_BACKGROUNDS)


@pytest.mark.parametrize("name", SRD_KIT_BACKGROUNDS)
def test_srd_kits_match_option_a(name):
    coins, items = SRD_KITS[name]
    entry = BACKGROUND_EQUIPMENT_2024[name]
    assert entry["coins_cp"] == coins
    assert [(i[0], i[5], i[6], i[7]) for i in entry["items"]] == items


@pytest.mark.parametrize("name", BACKGROUNDS_WITHOUT_SRD_KIT)
def test_other_backgrounds_have_gold_only(name):
    entry = BACKGROUND_EQUIPMENT_2024[name]
    assert entry["coins_cp"] == 5000
    assert entry["items"] == []


def test_option_b_is_fifty_gold_for_all():
    assert OPTION_B_CP == 5000
    assert all(e["option_b_cp"] == 5000 for e in BACKGROUND_EQUIPMENT_2024.values())


def test_item_names_are_known_with_matching_values():
    seeded = {}
    for kit in (*CLASS_EQUIPMENT.values(), *BACKGROUND_EQUIPMENT.values()):
        for item in kit["items"]:
            seeded.setdefault(item[0], item)
    gear = {g.name: g for g in GENERAL_STORE_GEAR}
    for item in _all_items():
        name, value_cp, symbol = item[0], item[1], item[2]
        assert name not in VARIANT_RENAMES
        if name in seeded:
            assert (value_cp, symbol) == (seeded[name][1], seeded[name][2]), name
        elif name in gear:
            assert value_cp == gear[name].value_cp, name
        else:
            assert value_cp > 0, name


def test_every_item_has_a_weight_or_a_reason():
    for item in _all_items():
        name = item[0]
        assert (
            name in STARTING_EQUIPMENT_WEIGHTS
            or name in NO_SRD_WEIGHT
            or name in STACKED_SEED_WEIGHTS
        ), name


def test_choice_groups_are_well_formed():
    for bg in BACKGROUND_EQUIPMENT_2024.values():
        groups = {}
        fixed = set()
        for item in bg["items"]:
            if item[6]:
                assert len(item[7]) <= 50
                groups.setdefault(item[7], []).append(item[0])
            else:
                assert item[7] == ""
                fixed.add(item[0])
        for slug, names in groups.items():
            assert len(names) >= 2, slug
            assert not fixed & set(names)
