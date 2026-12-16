"""Plain text for a feature's uses, recharge and level table. Pure: no database.

Each function takes a feature (an ``OptionFeature`` or anything with the same
five attributes) or a level table dict.
"""

from player_characters.models import ABILITIES
from player_characters.sheet import DASH, ability_modifier

_RECHARGE_LABELS = {
    "short": "short rest",
    "long": "long rest",
    "short_or_long": "short or long rest",
    "dawn": "dawn",
}
_ABILITY_LABELS = {key: label for key, _short, label in ABILITIES}


def recharge_label(key):
    """Return the lower-case label for a recharge key, or "" when blank."""
    return _RECHARGE_LABELS.get(key or "", "")


def _uses_noun(count):
    return f"{count} use" if count == 1 else f"{count} uses"


def uses_value(feature, bonus, scores):
    """Return the number of uses for a character, or None when there is none to show.

    Args:
        feature: Object with ``uses_kind``, ``uses_count`` and ``uses_ability``.
        bonus: The character's proficiency bonus.
        scores: Dict of ability key to score, or None when blank.
    """
    kind = feature.uses_kind
    if kind == "fixed":
        return feature.uses_count
    if kind == "proficiency":
        return bonus
    if kind == "ability":
        modifier = ability_modifier((scores or {}).get(feature.uses_ability))
        return None if modifier is None else max(1, modifier)
    return None


def _ability_phrase(feature):
    return f"{_ABILITY_LABELS.get(feature.uses_ability, feature.uses_ability)} modifier"


def uses_line(feature, bonus, scores):
    """Return the uses line for a character, for example "3 uses, long rest"."""
    recharge = recharge_label(feature.recharge)
    value = uses_value(feature, bonus, scores)
    if value is not None:
        return f"{_uses_noun(value)}, {recharge}" if recharge else _uses_noun(value)
    if feature.uses_kind == "ability":
        line = f"Uses: {_ability_phrase(feature)} (at least 1)"
        return f"{line}, {recharge}" if recharge else line
    return recharge[:1].upper() + recharge[1:]


def uses_summary(feature):
    """Return the uses text without a character, for example "3 uses, long rest"."""
    kind = feature.uses_kind
    if kind == "fixed":
        text = _uses_noun(feature.uses_count)
    elif kind == "proficiency":
        text = "Proficiency bonus uses"
    elif kind == "ability":
        text = f"{_ability_phrase(feature)} uses (at least 1)"
    else:
        text = ""
    recharge = recharge_label(feature.recharge)
    if text and recharge:
        return f"{text}, {recharge}"
    return text or recharge[:1].upper() + recharge[1:]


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
