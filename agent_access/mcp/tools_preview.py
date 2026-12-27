"""Agent tool: preview a character build from plain input, saving nothing."""

import dataclasses
from typing import Any

from character_build import ability_methods, preview
from character_build.training import Training
from player_characters.classes import prefetch_classes
from player_characters.models import Character

from .server import ToolError, agent_tool


def _items(value, label):
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ToolError(f"{label} must be a list of objects.")
    return value


def _class_picks(classes):
    picks = []
    for row in _items(classes, "classes"):
        if "class_id" not in row or "level" not in row:
            raise ToolError("Each class needs class_id and level.")
        picks.append(
            preview.ClassPick(
                _whole(row["class_id"], "class_id"),
                _whole(row["level"], "level"),
                None
                if row.get("subclass_id") is None
                else _whole(row["subclass_id"], "subclass_id"),
            )
        )
    return tuple(picks)


def _whole(value, label):
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ToolError(f"{label} must be a whole number.")
    return value


def _choice_picks(choices):
    picks = []
    for row in _items(choices, "choices"):
        if "feature_id" not in row:
            raise ToolError("Each choice needs feature_id.")
        parts = row.get("parts") or {}
        if not isinstance(parts, dict) or not all(
            isinstance(keys, list) and all(isinstance(k, str) for k in keys)
            for keys in parts.values()
        ):
            raise ToolError("parts must map an effect id to a list of strings.")
        value = row.get("value")
        picks.append(
            preview.ChoicePick(
                _whole(row["feature_id"], "feature_id"),
                _whole(row.get("slot", 0), "slot"),
                None if value is None else str(value),
                parts,
            )
        )
    return tuple(picks)


def _scores(base, scores):
    allowed = ability_methods.ability_keys()
    unknown = sorted(set(scores) - set(allowed))
    if unknown:
        raise ToolError(f"Unknown score {unknown[0]!r}. Use: {', '.join(allowed)}.")
    merged = dict(base)
    for key, value in scores.items():
        merged[key] = _whole(value, key)
    return merged


@agent_tool(read_only=True)
def preview_character(
    ctx,
    classes: list[dict[str, Any]] | None = None,
    species_id: int | None = None,
    background_id: int | None = None,
    edition: str | None = None,
    ability_method: str | None = None,
    scores: dict[str, int] | None = None,
    choices: list[dict[str, Any]] | None = None,
    from_character_id: int | None = None,
) -> dict[str, Any]:
    """Preview a character sheet with armor and weapon training. It saves nothing and writes no row.

    Use it to check a class, subclass, species or feature at any level, such as 3, 5
    or 11, without making a character. It reads club options, active or archived,
    in any edition.

    Arguments:
    - `classes` = list of `{class_id, level, subclass_id}`. `subclass_id` is optional.
      The first item is the first class. The total level is the sum of the levels, 1 to 20.
    - `species_id`, `background_id`: option ids from this club.
    - `edition`: "" (the club edition) or an edition name. `ability_method`: roll, array,
      point_buy or free (default). Both are only labels for the base scores.
    - `scores` = `{strength: 15, ...}` with full ability keys. A missing score is 10.
    - `choices` = list of `{feature_id, slot, value, parts}`. `slot` defaults to 0.
      `value` is the picked skill, feat id, option id or subclass id. `parts` maps an
      effect id to a list of strings.
    - `from_character_id`: start from a character in this club. The other arguments
      replace those parts. `classes` and `choices` replace the whole list; `scores`
      merge key by key. Unknown or other-club id gives the "No character" error.

    Leaves out: items, chosen spells, hand numbers (hand-entered max HP and AC),
    proficiency marks and adjustments. AC is worked with nothing worn. HP is fixed:
    the full die at level 1, then `die // 2 + 1` per level.

    Returns: `total_level`, `proficiency_bonus`, `class_levels`, `abilities`, `saves`,
    `skills`, `tools`, `features`, `pending_choices`, `pending_parts`, `sheet_numbers`,
    `ac`, `max_hp`, `hit_points`, `spellcasting`, `warnings` and `input` (the normalized
    input). `armor_training` and `weapon_training` list grants as `{key, label, sources}`.
    `training_known` is false when the sheet lacks data to judge training.
    An invalid pick is dropped and `warnings` names the feature.
    """
    try:
        with preview.refuse_writes():
            base = None
            if from_character_id is not None:
                character = (
                    prefetch_classes(Character.objects.for_club(ctx.club))
                    .filter(pk=from_character_id)
                    .first()
                )
                if not character:
                    raise ToolError(f"No character with id {from_character_id} in this club.")
                base = preview.from_character(character)
            if classes is None and base is None:
                raise ToolError("Give classes or from_character_id.")
            if base is None:
                base = preview.PreviewInput(classes=())
            changes = {}
            if classes is not None:
                changes["classes"] = _class_picks(classes)
            if species_id is not None:
                changes["species_id"] = species_id
            if background_id is not None:
                changes["background_id"] = background_id
            if edition is not None:
                changes["edition"] = edition
            if ability_method is not None:
                changes["ability_method"] = ability_method
            if scores is not None:
                if not isinstance(scores, dict):
                    raise ToolError("scores must be an object.")
                changes["scores"] = _scores(base.scores, scores)
            if choices is not None:
                changes["choices"] = _choice_picks(choices)
            inp = dataclasses.replace(base, **changes)
            character, state, warnings = preview.preview_state(
                ctx.club, inp, scope=preview.Scope.STAFF
            )
            sheet = preview.sheet_from_state(character, state, warnings)
            grants = Training(character, state).as_dict()
    except preview.PreviewError as error:
        raise ToolError(str(error)) from error
    return {**sheet.as_dict(), **grants, "input": dataclasses.asdict(inp)}
