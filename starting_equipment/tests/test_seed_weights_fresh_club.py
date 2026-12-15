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
from items.seed_weights import NO_SRD_WEIGHT, STACKED_SEED_WEIGHTS, STARTING_EQUIPMENT_WEIGHTS
from starting_equipment.kits_2024_backgrounds import BACKGROUND_EQUIPMENT_2024
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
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
    for kit in [*CLASS_EQUIPMENT_2024.values(), *BACKGROUND_EQUIPMENT_2024.values()]:
        for item_data in kit["items"]:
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
    tables = (
        {n.lower() for n in STARTING_EQUIPMENT_WEIGHTS}
        | {n.lower() for n in NO_SRD_WEIGHT}
        | {n.lower() for n in STACKED_SEED_WEIGHTS}
    )
    uncovered = {n for n in _seeded_names() if n.lower() not in tables}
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

    # Case-insensitive tables: "Ink Pen" (Sage) and "Ink pen" (Scholar's pack)
    # resolve to one club item, matched case-insensitively by pack seeding.
    weights_lower = {k.lower(): v for k, v in STARTING_EQUIPMENT_WEIGHTS.items()}
    stacked_lower = {k.lower(): v for k, v in STACKED_SEED_WEIGHTS.items()}
    no_weight_lower = {k.lower(): v for k, v in NO_SRD_WEIGHT.items()}

    for lower_name, (_exact_name, weight_hundredths) in items.items():
        if lower_name in weights_lower:
            expected = round(weights_lower[lower_name] * 100)
            assert weight_hundredths == expected, (
                f"{lower_name}: seeded {weight_hundredths}, expected {expected}"
            )
        elif lower_name in stacked_lower:
            weight_lb, weight_units = stacked_lower[lower_name]
            expected = round(weight_lb * 100)
            assert weight_hundredths == expected, (
                f"{lower_name}: seeded {weight_hundredths}, expected {expected}"
            )
        else:
            assert lower_name in no_weight_lower, f"{lower_name}: blank but not in NO_SRD_WEIGHT"
            assert weight_hundredths is None, f"{lower_name}: no-SRD-weight item has weight"


def test_existing_item_keeps_admin_weight_after_reseed(club):
    """Re-seeding starting equipment must not overwrite an admin-set weight."""
    seed_new_club(club)
    # Pre-set an admin weight on Arrows (0.10 lb, units 1)
    arrows = Item.objects.get(club=club, name__iexact="Arrows")
    arrows.weight_hundredth_lb = 10  # 0.10 lb
    arrows.weight_units = 1
    arrows.save(update_fields=["weight_hundredth_lb", "weight_units"])

    seed_new_club(club)

    arrows.refresh_from_db()
    assert arrows.weight_hundredth_lb == 10, "admin weight_hundredth_lb must not be overwritten"
    assert arrows.weight_units == 1, "admin weight_units must not be overwritten"
