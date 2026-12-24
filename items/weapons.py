"""Weapon validation and display without database access."""

import re

WEAPON_CATEGORIES = [
    ("simple_melee", "Simple melee"),
    ("simple_ranged", "Simple ranged"),
    ("martial_melee", "Martial melee"),
    ("martial_ranged", "Martial ranged"),
]
DAMAGE_TYPES = [
    (key, key.capitalize())
    for key in (
        "acid",
        "bludgeoning",
        "cold",
        "fire",
        "force",
        "lightning",
        "necrotic",
        "piercing",
        "poison",
        "psychic",
        "radiant",
        "slashing",
        "thunder",
    )
]
WEAPON_PROPERTIES = [
    ("ammunition", "Ammunition"),
    ("finesse", "Finesse"),
    ("heavy", "Heavy"),
    ("light", "Light"),
    ("loading", "Loading"),
    ("reach", "Reach"),
    ("special", "Special"),
    ("thrown", "Thrown"),
    ("two_handed", "Two-Handed"),
]
MASTERIES = [
    (key, key.capitalize())
    for key in ("cleave", "graze", "nick", "push", "sap", "slow", "topple", "vex")
]
WEAPON_NAMES = (
    "Club", "Dagger", "Greatclub", "Handaxe", "Javelin", "Light Hammer", "Mace", "Quarterstaff",
    "Sickle", "Spear", "Dart", "Light Crossbow", "Shortbow", "Sling", "Battleaxe", "Flail",
    "Glaive", "Greataxe", "Greatsword", "Halberd", "Lance", "Longsword", "Maul", "Morningstar",
    "Pike", "Rapier", "Scimitar", "Shortsword", "Trident", "Warhammer", "War Pick", "Whip",
    "Blowgun", "Hand Crossbow", "Heavy Crossbow", "Longbow", "Musket", "Pistol", "Net",
)  # fmt: skip


def name_key(name):
    """Return the weapon training key of a weapon name, such as ``hand_crossbow``."""
    return name.strip().lower().replace(" ", "_")


WEAPON_CATEGORY_KEYS = frozenset(dict(WEAPON_CATEGORIES))
DAMAGE_TYPE_KEYS = frozenset(dict(DAMAGE_TYPES))
WEAPON_PROPERTY_KEYS = frozenset(dict(WEAPON_PROPERTIES))
MASTERY_KEYS = frozenset(dict(MASTERIES))

_PROPERTY_LABELS = dict(WEAPON_PROPERTIES)
_RANGE_PROPERTIES = {"ammunition", "thrown"}
_DICE = re.compile(r"[1-9][0-9]?(d(4|6|8|10|12|20))?")


def _split_properties(value):
    return [key for part in value.split(",") if (key := part.strip())]


def property_keys(item):
    """Return the stored property keys, in order."""
    return _split_properties(item.weapon_properties)


def weapon_errors(
    weapon_category="",
    damage_dice="",
    damage_type="",
    versatile_dice="",
    weapon_properties="",
    range_normal_ft=None,
    range_long_ft=None,
    mastery="",
):
    """Return validation errors keyed by Item field name."""
    errors = {}
    for field, value, keys in (
        ("weapon_category", weapon_category, WEAPON_CATEGORY_KEYS),
        ("damage_type", damage_type, DAMAGE_TYPE_KEYS),
        ("mastery", mastery, MASTERY_KEYS),
    ):
        if value and value not in keys:
            errors[field] = "Choose a valid value."

    for field, dice in (("damage_dice", damage_dice), ("versatile_dice", versatile_dice)):
        if dice and not _DICE.fullmatch(dice):
            errors[field] = "Enter damage dice such as 1d8 or a flat number such as 1."

    properties = set(_split_properties(weapon_properties or ""))
    unknown = properties - WEAPON_PROPERTY_KEYS
    if unknown:
        errors["weapon_properties"] = f"Unknown weapon properties: {', '.join(sorted(unknown))}."
    has_range = range_normal_ft is not None or range_long_ft is not None
    if not weapon_category and any(
        (damage_dice, damage_type, versatile_dice, weapon_properties, has_range, mastery)
    ):
        errors["weapon_category"] = "Choose a category to set weapon stats."

    if damage_dice and not damage_type:
        errors["damage_type"] = "Damage dice need a damage type."
    if (damage_type or versatile_dice) and not damage_dice:
        errors["damage_dice"] = "A damage type or versatile dice need damage dice."

    needs_range = bool(properties & _RANGE_PROPERTIES)
    if (has_range or needs_range) and (range_normal_ft is None or range_long_ft is None):
        field = "range_normal_ft" if range_normal_ft is None else "range_long_ft"
        errors[field] = "Enter both normal and long range."
    elif isinstance(range_normal_ft, int) and isinstance(range_long_ft, int):
        if range_long_ft < range_normal_ft:
            errors["range_long_ft"] = "Long range must be at least normal range."

    if has_range and not needs_range:
        errors.setdefault("weapon_properties", "A range needs Ammunition or Thrown.")
    return errors


def properties_text(item, edition):
    """Format weapon properties, range, versatile damage and edition-specific mastery."""
    parts = []
    for key in property_keys(item):
        label = _PROPERTY_LABELS[key]
        if key in _RANGE_PROPERTIES and item.range_normal_ft is not None:
            label += f" (Range {item.range_normal_ft}/{item.range_long_ft})"
        parts.append(label)
    if item.versatile_dice:
        parts.append(f"Versatile ({item.versatile_dice})")
    if edition == "2024" and item.mastery:
        parts.append(f"Mastery: {item.mastery.capitalize()}")
    return ", ".join(parts)


def damage_text(item):
    """Format damage dice or flat damage with its damage type."""
    return f"{item.damage_dice} {item.damage_type}" if item.damage_dice else ""
