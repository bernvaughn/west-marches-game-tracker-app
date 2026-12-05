"""Fresh-club coverage of SRD weights on the starting-equipment seed.

Every item created by the starting-equipment seed (class/background equipment
and pack contents) must either seed with its SRD weight or be named in
``NO_SRD_WEIGHT`` with a short reason. A new seed item added with neither a
weight nor a no-weight entry makes this test fail.

Item names are matched case-insensitively because pack seeding matches content
items case-insensitively (e.g. Sage's "Ink Pen" and the Scholar's pack's "Ink
pen" resolve to a single club item).
"""

import pytest

from accounts.club_seeding import seed_new_club
from items.models import Item
from items.pack_seeding import PACKS
from items.seed_weights import NO_SRD_WEIGHT, STARTING_EQUIPMENT_WEIGHTS
from starting_equipment.seeding import BACKGROUND_EQUIPMENT, CLASS_EQUIPMENT

pytestmark = [pytest.mark.django_db]


def _seeded_names():
    """Every item name the starting-equipment seed creates."""
    names = set()
    for class_data in CLASS_EQUIPMENT.values():
        for item_data in class_data["items"]:
            names.add(item_data[0])
    for bg_data in BACKGROUND_EQUIPMENT.values():
        for item_data in bg_data["items"]:
            names.add(item_data[0])
    for contents in PACKS.values():
        for slot in contents:
            options = slot if isinstance(slot, list) else [slot]
            for option in options:
                names.add(option[0])
    return names


def _seeded_names_lower():
    return {name.lower() for name in _seeded_names()}


def _club_items(club):
    """{lowercase name: (name, weight_hundredth_lb)} for seeded club items."""
    seeded_lower = _seeded_names_lower()
    return {
        row["name"].lower(): (row["name"], row["weight_hundredth_lb"])
        for row in Item.objects.filter(club=club).values("name", "weight_hundredth_lb")
        if row["name"].lower() in seeded_lower
    }


def test_no_name_in_both_tables():
    """An item is either weighted or no-SRD-weight, never both."""
    overlap = set(STARTING_EQUIPMENT_WEIGHTS) & set(NO_SRD_WEIGHT)
    assert not overlap, f"in both tables: {sorted(overlap)}"


def test_every_seeded_name_is_covered():
    """Every seeded name has a weight or a no-SRD-weight entry."""
    uncovered = _seeded_names() - set(STARTING_EQUIPMENT_WEIGHTS) - set(NO_SRD_WEIGHT)
    assert not uncovered, f"no weight and no no-weight entry: {sorted(uncovered)}"


def test_table_matches_gear_on_overlap():
    """Weights for names that also appear in shops/gear.py match it."""
    from shops.gear import GENERAL_STORE_GEAR

    gear = {g.name: g.weight_lb for g in GENERAL_STORE_GEAR if g.weight_lb is not None}
    for name, lb in STARTING_EQUIPMENT_WEIGHTS.items():
        if name in gear:
            assert lb == gear[name], f"{name}: table {lb} != gear {gear[name]}"


def test_fresh_club_seeds_weights(club):
    """A fresh club seeds weights on all seeded items except the no-SRD-weight ones."""
    seed_new_club(club)
    items = _club_items(club)

    # Every seeded name exists on the fresh club (case-insensitive).
    missing = _seeded_names_lower() - set(items)
    assert not missing, f"seeded names missing from club: {sorted(missing)}"

    for lower_name, (_exact_name, weight_hundredths) in items.items():
        exact = next(n for n in _seeded_names() if n.lower() == lower_name)
        if exact in STARTING_EQUIPMENT_WEIGHTS:
            expected = round(STARTING_EQUIPMENT_WEIGHTS[exact] * 100)
            assert weight_hundredths == expected, (
                f"{exact}: seeded {weight_hundredths}, expected {expected}"
            )
        else:
            assert exact in NO_SRD_WEIGHT, f"{exact}: blank but not in NO_SRD_WEIGHT"
            assert weight_hundredths is None, f"{exact}: no-SRD-weight item has weight"
