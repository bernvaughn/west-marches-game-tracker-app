"""Armor data on an item: base AC, Dexterity rule and AC bonus.

The Dexterity rule is set exactly when the base AC is set. A bonus is a shield, a ring
or a magic plus on armor. This module reads no database.
"""

from core.formatting import format_modifier

DEX_RULES = [
    ("full", "Full Dexterity (light)"),
    ("max2", "Dexterity, at most 2 (medium)"),
    ("none", "No Dexterity (heavy)"),
]
DEX_KEYS = frozenset(key for key, _label in DEX_RULES)
ROLES = [("armor", "Armor"), ("shield", "Shield"), ("bonus", "Bonus")]
ROLE_KEYS = frozenset(key for key, _label in ROLES)
BASE_MIN, BASE_MAX = 1, 30
BONUS_MIN, BONUS_MAX = -10, 10

_DEX_TEXT = {"full": " + Dex", "max2": " + Dex (max 2)", "none": ""}


def armor_errors(base_ac, dex, bonus):
    """Return {field: message} for bad armor data. Empty when valid."""
    errors = {}
    dex = dex or ""
    if base_ac is not None and not BASE_MIN <= base_ac <= BASE_MAX:
        errors["armor_base_ac"] = f"Base AC is {BASE_MIN} to {BASE_MAX}."
    if bonus is not None and (bonus == 0 or not BONUS_MIN <= bonus <= BONUS_MAX):
        errors["ac_bonus"] = f"The AC bonus is {BONUS_MIN} to {BONUS_MAX}, not 0."
    if dex and dex not in DEX_KEYS:
        errors["armor_dex"] = "Unknown Dexterity rule."
    elif dex and base_ac is None:
        errors["armor_dex"] = "A Dexterity rule needs a base AC."
    elif base_ac is not None and not dex:
        errors["armor_dex"] = "Base AC needs a Dexterity rule."
    return errors


def category(item):
    """Return light, medium, heavy or shield for an armor item, else an empty string."""
    if item.armor_base_ac is not None:
        return {"full": "light", "max2": "medium", "none": "heavy"}.get(item.armor_dex or "", "")
    if item.ac_bonus is not None and "shield" in item.name.lower():
        return "shield"
    return ""


def parse_dex(text):
    """Return the Dexterity rule key for a key or label, any case. Blank gives "".

    Raises:
        ValueError: when the text matches no rule.
    """
    cleaned = (text or "").strip().lower()
    if not cleaned:
        return ""
    for key, label in DEX_RULES:
        if cleaned in (key, label.lower()):
            return key
    raise ValueError(f"Unknown Dexterity rule {text!r}.")


def dex_value(rule, mod):
    """Return the Dexterity modifier a rule lets through, or None for a blank score."""
    if rule == "none":
        return 0
    if mod is None:
        return None
    return min(mod, 2) if rule == "max2" else mod


def describe(item, role=None):
    """Return the armor data in short words, such as "AC 14 + Dex (max 2)"."""
    base, bonus = item.armor_base_ac, item.ac_bonus
    if base is not None:
        text = f"AC {base}{_DEX_TEXT.get(item.armor_dex, '')}"
        return f"{text}, {format_modifier(bonus)} magic" if bonus else text
    if bonus:
        return (
            f"Shield {format_modifier(bonus)}"
            if role == "shield"
            else f"AC bonus {format_modifier(bonus)}"
        )
    return ""


def card_text(item):
    """Return the AC rule for a printed card: "AC 11 + Dex", "AC 16" or "+2 AC"."""
    if item.armor_base_ac is not None:
        return describe(item)
    if item.ac_bonus:
        return f"{format_modifier(item.ac_bonus)} AC"
    return ""


def roles_for(item):
    """Return the roles a player can give an item."""
    if item.armor_base_ac is not None:
        return ["armor"]
    if item.ac_bonus:
        return ["shield", "bonus"]
    return []
