"""Pin the SRD 5.2.1 Option A class kits in CLASS_EQUIPMENT_2024 (no database)."""

from collections import Counter

import pytest

from character_options.defaults import DEFAULT_CLASSES
from items.seed_weights import NO_SRD_WEIGHT, STACKED_SEED_WEIGHTS, STARTING_EQUIPMENT_WEIGHTS
from shops.gear import GENERAL_STORE_GEAR
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024, NEW_ITEM_PRICES_CP
from starting_equipment.management.commands.fix_srd_prices_and_2014_kits import (
    OLD_BACKGROUND_KITS,
)
from starting_equipment.seeding import (
    BACKGROUND_EQUIPMENT,
    CATALOGUE_ITEMS,
    CLASS_EQUIPMENT,
    SRD_PRICES_CP,
)

pytestmark = pytest.mark.story("U367")

_BARD_INSTRUMENTS = [
    "Lute (Musical Instrument)",
    "Flute (Musical Instrument)",
    "Lyre (Musical Instrument)",
    "Horn (Musical Instrument)",
    "Drum (Musical Instrument)",
    "Bagpipes (Musical Instrument)",
    "Dulcimer (Musical Instrument)",
    "Pan Flute (Musical Instrument)",
    "Shawm (Musical Instrument)",
    "Viol (Musical Instrument)",
]
_MONK_TOOLS = [
    "Woodcarver's Tools (Artisan's Tools)",
    "Brewer's Supplies (Artisan's Tools)",
    "Calligrapher's Supplies (Artisan's Tools)",
    "Carpenter's Tools (Artisan's Tools)",
    "Leatherworker's Tools (Artisan's Tools)",
    "Mason's Tools (Artisan's Tools)",
    "Potter's Tools (Artisan's Tools)",
    "Smith's Tools (Artisan's Tools)",
    "Tinker's Tools (Artisan's Tools)",
    "Weaver's Tools (Artisan's Tools)",
    "Alchemist's Supplies (Artisan's Tools)",
    "Cartographer's Tools (Artisan's Tools)",
    "Cobbler's Tools (Artisan's Tools)",
    "Cook's Utensils (Artisan's Tools)",
    "Glassblower's Tools (Artisan's Tools)",
    "Jeweler's Tools (Artisan's Tools)",
    "Painter's Supplies (Artisan's Tools)",
]


def _monk_names():
    """Old tools, old instruments, then the appended new tools and instruments."""
    return _MONK_TOOLS[:10] + _BARD_INSTRUMENTS[:5] + _MONK_TOOLS[10:] + _BARD_INSTRUMENTS[5:]


# class -> (coins_cp, option_b_cp, [(name, quantity, is_choice, group)])
EXPECTED = {
    "Barbarian": (
        1500,
        7500,
        [("Greataxe", 1), ("Handaxe", 4), ("Explorer's Pack", 1)],
    ),
    "Bard": (
        1900,
        9000,
        [("Leather Armor", 1), ("Dagger", 2), ("Entertainer's Pack", 1)]
        + [(n, 1, True, "instrument") for n in _BARD_INSTRUMENTS],
    ),
    "Cleric": (
        700,
        11000,
        [
            ("Chain Shirt", 1),
            ("Shield", 1),
            ("Mace", 1),
            ("Amulet (Holy Symbol)", 1),
            ("Priest's Pack", 1),
        ],
    ),
    "Druid": (
        900,
        5000,
        [
            ("Leather Armor", 1),
            ("Shield", 1),
            ("Sickle", 1),
            ("Quarterstaff", 1),
            ("Explorer's Pack", 1),
            ("Herbalism Kit", 1),
        ],
    ),
    # Fighter has two kits: kit B is pinned in test_fighter_has_kit_a_and_kit_b.
    "Fighter": (
        0,
        15500,
        [
            ("Chain Mail", 1, True, "kit/a"),
            ("Greatsword", 1, True, "kit/a"),
            ("Flail", 1, True, "kit/a"),
            ("Javelin", 8, True, "kit/a"),
            ("Dungeoneer's Pack", 1, True, "kit/a"),
            ("Studded Leather Armor", 1, True, "kit/b"),
            ("Scimitar", 1, True, "kit/b"),
            ("Shortsword", 1, True, "kit/b"),
            ("Longbow", 1, True, "kit/b"),
            ("Arrows", 20, True, "kit/b"),
            ("Quiver", 1, True, "kit/b"),
            ("Dungeoneer's Pack", 1, True, "kit/b"),
        ],
    ),
    "Monk": (
        1100,
        5000,
        [("Spear", 1), ("Dagger", 5), ("Explorer's Pack", 1)]
        + [(n, 1, True, "tools_or_instrument") for n in _monk_names()],
    ),
    "Paladin": (
        900,
        15000,
        [
            ("Chain Mail", 1),
            ("Shield", 1),
            ("Longsword", 1),
            ("Javelin", 6),
            ("Amulet (Holy Symbol)", 1),
            ("Priest's Pack", 1),
        ],
    ),
    "Ranger": (
        700,
        15000,
        [
            ("Studded Leather Armor", 1),
            ("Scimitar", 1),
            ("Shortsword", 1),
            ("Longbow", 1),
            ("Arrows", 20),
            ("Quiver", 1),
            ("Sprig of Mistletoe (Druidic Focus)", 1),
            ("Explorer's Pack", 1),
        ],
    ),
    "Rogue": (
        800,
        10000,
        [
            ("Leather Armor", 1),
            ("Dagger", 2),
            ("Shortsword", 1),
            ("Shortbow", 1),
            ("Arrows", 20),
            ("Quiver", 1),
            ("Thieves' Tools", 1),
            ("Burglar's Pack", 1),
        ],
    ),
    "Sorcerer": (
        2800,
        5000,
        [
            ("Spear", 1),
            ("Dagger", 2),
            ("Crystal (Arcane Focus)", 1),
            ("Dungeoneer's Pack", 1),
        ],
    ),
    "Warlock": (
        1500,
        10000,
        [
            ("Leather Armor", 1),
            ("Sickle", 1),
            ("Dagger", 2),
            ("Orb (Arcane Focus)", 1),
            ("Book", 1),
            ("Scholar's Pack", 1),
        ],
    ),
    "Wizard": (
        500,
        5500,
        [
            ("Dagger", 2),
            ("Quarterstaff", 1),
            ("Robe", 1),
            ("Spellbook", 1),
            ("Scholar's Pack", 1),
        ],
    ),
}


def _lines(items):
    return [(i[0], i[5], i[6], i[7]) for i in items]


def _expected_lines(rows):
    out = []
    for row in rows:
        if len(row) == 2:
            out.append((row[0], row[1], False, ""))
        else:
            out.append(row)
    return out


def test_keys_are_the_twelve_default_classes():
    assert set(CLASS_EQUIPMENT_2024) == set(DEFAULT_CLASSES)
    assert len(CLASS_EQUIPMENT_2024) == 12
    assert "Pugilist" not in CLASS_EQUIPMENT_2024


@pytest.mark.parametrize("class_name", DEFAULT_CLASSES)
def test_kit_matches_srd_option_a(class_name):
    coins, option_b, rows = EXPECTED[class_name]
    entry = CLASS_EQUIPMENT_2024[class_name]
    assert entry["coins_cp"] == coins
    assert entry["option_b_cp"] == option_b
    assert _lines(entry["items"]) == _expected_lines(rows)


@pytest.mark.parametrize("class_name", DEFAULT_CLASSES)
def test_choice_group_rules(class_name):
    items = CLASS_EQUIPMENT_2024[class_name]["items"]
    assert all(len(i) == 8 for i in items)
    fixed = {i[0] for i in items if not i[6]}
    groups = {}
    for i in items:
        if i[6]:
            assert i[7], f"{i[0]}: choice line without group"
            assert len(i[7]) <= 50
            groups.setdefault(i[7], []).append(i[0])
        else:
            assert i[7] == "", f"{i[0]}: fixed line has a group"
    for group, names in groups.items():
        assert len(names) >= 2, group
        assert len(names) == len(set(names)), f"duplicate in {group}"
        assert not fixed & set(names), f"{group} overlaps a fixed line"
    line_counts = Counter(_lines(items))
    assert all(n == 1 for n in line_counts.values())


@pytest.mark.story("U881")
def test_fighter_has_kit_a_and_kit_b_with_own_gold():
    fighter = CLASS_EQUIPMENT_2024["Fighter"]
    assert fighter["option_coins_cp"] == {"kit/a": 400, "kit/b": 1100}
    assert fighter["option_b_cp"] == 15500
    assert {i[7] for i in fighter["items"]} == {"kit/a", "kit/b"}
    assert all(i[6] for i in fighter["items"])


def test_bard_and_monk_groups_and_defaults():
    bard = CLASS_EQUIPMENT_2024["Bard"]["items"]
    assert [i[0] for i in bard if i[6]] == _BARD_INSTRUMENTS
    assert {i[7] for i in bard if i[6]} == {"instrument"}
    monk = CLASS_EQUIPMENT_2024["Monk"]["items"]
    assert [i[0] for i in monk if i[6]] == _monk_names()
    assert {i[7] for i in monk if i[6]} == {"tools_or_instrument"}
    for name, entry in CLASS_EQUIPMENT_2024.items():
        if name not in ("Bard", "Monk", "Fighter"):
            assert not any(i[6] for i in entry["items"]), name


# Names the 2014 background kits used to seed alone. Their kits are gone, so the 2024 kit
# holds the only spec. A price corrected to the SRD is pinned in SRD_PRICES_CP.
_ONLY_IN_OLD_KITS = {name for kit in OLD_BACKGROUND_KITS.values() for name, *_ in kit}


def _known_specs():
    """name -> (value_cp, symbol, rarity) from the existing seed, first one wins."""
    specs = {}
    sources = list(CLASS_EQUIPMENT.values()) + list(BACKGROUND_EQUIPMENT.values())
    sources.append({"items": CATALOGUE_ITEMS})
    for source in sources:
        for i in source["items"]:
            specs.setdefault(i[0], (i[1], i[2], i[3]))
    return specs


def test_every_name_is_known_or_declared_new():
    known = _known_specs()
    gear = {g.name: g for g in GENERAL_STORE_GEAR}
    seen_new = set()
    for entry in CLASS_EQUIPMENT_2024.values():
        for name, value_cp, symbol, rarity, _magic, *_rest in entry["items"]:
            if name in NEW_ITEM_PRICES_CP:
                assert value_cp == NEW_ITEM_PRICES_CP[name], name
                seen_new.add(name)
            elif name in known:
                assert (value_cp, symbol, rarity) == known[name], name
            elif name in _ONLY_IN_OLD_KITS:
                if name in SRD_PRICES_CP:
                    assert value_cp == SRD_PRICES_CP[name], name
            else:
                assert name in gear, f"{name} is neither seeded, in gear, nor declared new"
                assert value_cp == gear[name].value_cp, name
                assert symbol == gear[name].icon, name
    assert seen_new == set(NEW_ITEM_PRICES_CP)
    for name in NEW_ITEM_PRICES_CP:
        assert name not in known
        assert name not in gear


def test_every_name_has_a_weight_row():
    covered = {
        n.lower()
        for n in list(STARTING_EQUIPMENT_WEIGHTS) + list(NO_SRD_WEIGHT) + list(STACKED_SEED_WEIGHTS)
    }
    names = {i[0] for e in CLASS_EQUIPMENT_2024.values() for i in e["items"]}
    assert {n for n in names if n.lower() not in covered} == set()
