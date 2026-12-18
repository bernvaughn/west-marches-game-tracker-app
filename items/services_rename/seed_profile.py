"""Seed profile builder for the rename service.

Builds a lookup of seeded item profiles from gear and starting equipment seeds,
used to verify that an item matches its seed before renaming.
"""

from shops.gear import GENERAL_STORE_GEAR
from starting_equipment.seeding import (
    BACKGROUND_EQUIPMENT,
    CLASS_EQUIPMENT,
    REPLACED_PRICES_CP,
    STACKED_AMMO_SPECS,
)


def _build_seed_profile():
    """Build a lookup of seeded item profiles from gear and starting equipment seeds.

    Returns dict: name -> (value_cp, symbol, description)
    """
    profile = {}

    # From GENERAL_STORE_GEAR
    for gear in GENERAL_STORE_GEAR:
        profile[gear.name] = (gear.value_cp, gear.icon, gear.description)

    # From CLASS_EQUIPMENT
    for class_data in CLASS_EQUIPMENT.values():
        for item_data in class_data["items"]:
            name, value_cp, symbol, rarity, magic_type, qty, is_choice, choice_group = item_data
            if name not in profile:
                profile[name] = (value_cp, symbol, "")

    # From BACKGROUND_EQUIPMENT
    for bg_data in BACKGROUND_EQUIPMENT.values():
        for item_data in bg_data["items"]:
            name, value_cp, symbol, rarity, magic_type, qty, is_choice, choice_group = item_data
            if name not in profile:
                profile[name] = (value_cp, symbol, "")

    # Stacked ammo specs may add extra items
    for name, (
        value_cp,
        symbol,
        _rarity,
        _magic_type,
        _unit_name,
        _value_units,
    ) in STACKED_AMMO_SPECS.items():
        if name not in profile:
            profile[name] = (value_cp, symbol, "")

    return profile


SEED_PROFILE = _build_seed_profile()


def _item_matches_seed(item, seed_name: str) -> tuple[bool, list[str]]:
    """Check if item's value_cp, symbol, description match the seed profile for seed_name.

    Returns (matches, list_of_mismatch_reasons).
    """
    if seed_name not in SEED_PROFILE:
        return True, []  # No seed profile means we can't verify; treat as match

    expected_value, expected_symbol, expected_desc = SEED_PROFILE[seed_name]
    reasons = []
    if item.value_cp not in (expected_value, REPLACED_PRICES_CP.get(seed_name)):
        reasons.append(f"value_cp {item.value_cp} != seed {expected_value}")
    if item.symbol != expected_symbol:
        reasons.append(f"symbol {item.symbol!r} != seed {expected_symbol!r}")
    if item.description != expected_desc:
        reasons.append("description differs from seed")
    return len(reasons) == 0, reasons
