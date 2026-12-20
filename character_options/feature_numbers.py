"""Plain text for a feature's uses, recharge and level table. Pure: no database.

Each function takes a feature (an ``OptionFeature`` or anything with the same
five attributes) or a level table dict.
"""

from character_options import rules
from player_characters.models import ABILITIES
from player_characters.sheet import DASH, ability_modifier

_RECHARGE_LABELS = {
    "short": "short rest",
    "long": "long rest",
    "long_dice": "after a number of long rests",
    "short_or_long": "short or long rest",
    "short_one": "one on a short rest, all on a long rest",
    "dawn": "dawn",
}
_ABILITY_LABELS = {key: label for key, _short, label in ABILITIES}


def recharge_label(key):
    """Return the lower-case label for a recharge key, or "" when blank."""
    return _RECHARGE_LABELS.get(key or "", "")


def _uses_noun(count):
    return f"{count} use" if count == 1 else f"{count} uses"


def uses_value(feature, bonus, scores, level=None):
    """Return the number of uses for a character, or None when there is none to show.

    Args:
        feature: Object with ``uses_kind``, ``uses_count`` and ``uses_ability``.
        bonus: The character's proficiency bonus.
        scores: Dict of ability key to score, or None when blank.
        level: The feature's class level. Only ``table`` uses read it.
    """
    kind = feature.uses_kind
    if kind == "fixed":
        return feature.uses_count
    if kind == "proficiency":
        return bonus
    if kind == "ability":
        modifier = ability_modifier((scores or {}).get(feature.uses_ability))
        return None if modifier is None else max(1, modifier)
    if kind == "table" and level is not None:
        row = level_row(feature.level_table, level)
        value = rules.table_uses(row["values"][0]) if row else None
        return value if isinstance(value, int) else None
    return None


def _ability_phrase(feature):
    return f"{_ABILITY_LABELS.get(feature.uses_ability, feature.uses_ability)} modifier"


def pool_amount(resource, amount):
    """Describe an amount spent from a class pool."""
    label = rules.resource_label(resource)
    if resource in ("focus_points", "sorcery_points"):
        return f"{amount} {label.removesuffix('s') if amount == 1 else label}"
    if resource == "psionic_energy_dice":
        return f"{amount} {'Psionic Energy Die' if amount == 1 else label}"
    return f"{_uses_noun(amount)} of {label}"


def restore_phrase(restore_with):
    """Describe what to spend to restore a use."""
    kind = restore_with.get("kind")
    if kind == "resource":
        return f"spend {pool_amount(restore_with['resource'], restore_with['amount'])}"
    if kind == "pact_slot":
        return "spend a Pact Magic slot"
    if kind == "spell_slot":
        level = restore_with["min_level"]
        return "spend a spell slot" if level == 1 else f"spend a level {level}+ spell slot"
    return ""


def recharge_text(feature):
    """Return the recharge phrase, with the dice for a recharge after a number of long rests."""
    dice = (getattr(feature, "recharge_dice", "") or "").strip()
    if feature.recharge == "long_dice" and dice:
        return f"after {dice} long rests"
    return recharge_label(feature.recharge)


def _uses_with_recharge(feature, text):
    pool = rules.resource_label(getattr(feature, "resource", ""))
    if pool and text:
        text = f"{text} ({pool})"
    recharge = recharge_text(feature)
    if not text:
        return recharge[:1].upper() + recharge[1:]
    if recharge:
        text = f"{text}, {recharge}"
    phrase = restore_phrase(getattr(feature, "restore_with", None) or {})
    return f"{text}; or {phrase}" if phrase else text


def _unlimited_row(feature, level):
    row = level_row(feature.level_table, level) if level is not None else None
    return row is not None and rules.table_uses(row["values"][0]) == rules.UNLIMITED


def uses_line(feature, bonus, scores, level=None):
    """Return the uses line for a character, for example "3 uses, long rest"."""
    value = uses_value(feature, bonus, scores, level)
    text = ""
    if value is not None:
        text = _uses_noun(value)
    elif feature.uses_kind == "table" and _unlimited_row(feature, level):
        text = "Unlimited uses"
    elif feature.uses_kind == "table":
        text = "Uses from the level table"
    elif feature.uses_kind == "ability":
        text = f"Uses: {_ability_phrase(feature)} (at least 1)"
    return _uses_with_recharge(feature, text)


def uses_summary(feature):
    """Return the uses text without a character, for example "3 uses, long rest"."""
    kind = feature.uses_kind
    if kind == "fixed":
        text = _uses_noun(feature.uses_count)
    elif kind == "proficiency":
        text = "Proficiency bonus uses"
    elif kind == "ability":
        text = f"{_ability_phrase(feature)} uses (at least 1)"
    elif kind == "table":
        text = "Uses from the level table"
    else:
        text = ""
    return _uses_with_recharge(feature, text)


def level_row(table, level):
    """Return the last row whose level is at most ``level``, or None."""
    if not table:
        return None
    found = None
    for row in table.get("rows", []):
        if row["level"] <= level:
            found = row
    return found


def level_row_text(table, row):
    """Return "Energy dice: 6d8" for a row, columns joined with " · "."""
    if row is None or not table:
        return ""
    return " · ".join(
        f"{name}: {value or DASH}"
        for name, value in zip(table["columns"], row["values"], strict=True)
    )


def table_summary(table):
    """Return the whole table as one line, without a character."""
    if not table:
        return ""
    columns, rows = table["columns"], table["rows"]
    if len(columns) == 1:
        parts = [f"{row['values'][0] or DASH} at level {row['level']}" for row in rows]
        return f"{columns[0]}: " + ", ".join(parts)
    return "; ".join(
        f"Level {row['level']}: "
        + ", ".join(
            f"{name} {value or DASH}" for name, value in zip(columns, row["values"], strict=True)
        )
        for row in rows
    )


def formula_value(formula, level, scores):
    """Return a formula's number for a character, or None when its ability score is blank.

    Args:
        formula: Normalized formula dict (name, per_level, divisor, ability).
        level: The class level or total level the feature follows.
        scores: Dict of ability key to score, or None.
    """
    base = (level * formula["per_level"]) // formula.get("divisor", 1)
    ability = formula.get("ability") or ""
    if not ability:
        return max(0, base)
    modifier = ability_modifier((scores or {}).get(ability))
    return None if modifier is None else max(0, base + modifier)


def formula_summary(formula):
    """Return a formula as text without a character, for example "3 × level"."""
    per_level = formula["per_level"]
    divisor = formula.get("divisor", 1)
    parts = []
    if per_level:
        if divisor > 1:
            times = "level" if per_level == 1 else f"{per_level} × level"
            parts.append(f"{times} ÷ {divisor} (round down)")
        else:
            parts.append("level" if per_level == 1 else f"{per_level} × level")
    ability = formula.get("ability") or ""
    if ability:
        parts.append(f"{_ABILITY_LABELS.get(ability, ability)} modifier")
    return " + ".join(parts)


def formulas_summary(formulas):
    """Return all formulas as one line, for example "Temp HP: 3 × level; Max CR: level ÷ 3"."""
    return "; ".join(f"{f['name']}: {formula_summary(f)}" for f in formulas or [])


def formula_values(formulas, level, scores):
    """Return ``[(name, text)]`` for a character. A blank score gives the summary text."""
    result = []
    for formula in formulas or []:
        value = formula_value(formula, level, scores)
        result.append((formula["name"], formula_summary(formula) if value is None else str(value)))
    return result
