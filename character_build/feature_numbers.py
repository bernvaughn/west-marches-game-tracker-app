"""A feature's uses, level-table values and formulas for one character."""

from dataclasses import dataclass, field

from character_build import build, numbers
from character_options import feature_numbers


@dataclass(frozen=True)
class FeatureNumbers:
    """The numbers one feature row shows for a character."""

    uses_text: str = ""
    uses_count: int | None = None
    recharge: str = ""
    level_values: dict = field(default_factory=dict)
    level_text: str = ""


def feature_level(row, state):
    """Return the feature's class level, or the total level for other features."""
    feature = row.feature
    class_id = None
    if row.source_kind == "class":
        class_id = feature.character_class_id
    elif row.source_kind == "subclass" and feature.subclass is not None:
        class_id = feature.subclass.character_class_id
    for entry in state.levels:
        if class_id is not None and entry.character_class.pk == class_id:
            return entry.level
    return state.total


def temp_hp_gain(feature, bonus):
    """Return ``(total, text)`` for the feature's temp HP effects, or ``(0, "")``."""
    total = 0
    parts = []
    for effect in feature.effects or []:
        if effect.get("target") != "temp_hp":
            continue
        value = effect.get("value", 0)
        if effect.get("amount") == "proficiency_times":
            total += value * bonus
            parts.append(f"{value} x Proficiency bonus")
        else:
            total += value
            parts.append(str(value))
    if not total:
        return 0, ""
    return total, f"Temp HP {total} ({' + '.join(parts)})"


def for_row(row, state, *, scores=None):
    """Return ``FeatureNumbers`` for one ``build.FeatureRow`` and ``build.BuildState``."""
    feature = row.feature
    if feature is None:
        return FeatureNumbers()
    bonus = build.proficiency_bonus(state.total)
    if scores is None:
        scores = numbers.ability_scores(state.character, build=state)
    level = feature_level(row, state)
    uses_text = feature_numbers.uses_line(feature, bonus, scores, level=level)
    table = feature.level_table
    chosen = feature_numbers.level_row(table, level)
    values = dict(zip(table["columns"], chosen["values"], strict=True)) if chosen else {}
    parts = [feature_numbers.level_row_text(table, chosen)] if chosen else []
    formulas = feature_numbers.formula_values(feature.formulas, level, scores)
    values.update(formulas)
    parts.extend(f"{name}: {value}" for name, value in formulas)
    temp_total, temp_text = temp_hp_gain(feature, bonus)
    if temp_total:
        values["Temp HP"] = temp_total
        parts.append(temp_text)
    return FeatureNumbers(
        uses_text=uses_text,
        uses_count=feature_numbers.uses_value(feature, bonus, scores, level=level),
        recharge=feature_numbers.recharge_text(feature),
        level_values=values,
        level_text=" · ".join(parts),
    )
