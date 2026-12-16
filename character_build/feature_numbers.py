"""A feature's uses and level-table text for one character."""

from dataclasses import dataclass, field

from character_build import build
from character_options import feature_numbers
from player_characters.models import ABILITIES


@dataclass(frozen=True)
class FeatureNumbers:
    """The numbers one feature row shows for a character."""

    uses_text: str = ""
    level_values: dict = field(default_factory=dict)
    level_text: str = ""


def _feature_level(row, state):
    """Return the level that picks the table row: the feature's class level, else total."""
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


def for_row(row, state):
    """Return ``FeatureNumbers`` for one ``build.FeatureRow`` and ``build.BuildState``."""
    feature = row.feature
    if feature is None:
        return FeatureNumbers()
    bonus = build.proficiency_bonus(state.total)
    scores = {key: getattr(state.character, key, None) for key, _short, _label in ABILITIES}
    uses_text = feature_numbers.uses_line(feature, bonus, scores)
    table = feature.level_table
    chosen = feature_numbers.level_row(table, _feature_level(row, state))
    if chosen is None:
        return FeatureNumbers(uses_text=uses_text)
    values = dict(zip(table["columns"], chosen["values"], strict=True))
    return FeatureNumbers(
        uses_text=uses_text,
        level_values=values,
        level_text=feature_numbers.level_row_text(table, chosen),
    )
