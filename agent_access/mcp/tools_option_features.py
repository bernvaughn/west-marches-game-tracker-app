"""Agent tools: propose class, species, subclass and background features (A79).

An option choice needs at least one option.
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


def _submit(ctx, mcp_ctx, kind, noun, values, note, idempotency_key):
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw = {k: v for k, v in values.items() if v is not None}
    return submit_proposal(
        ctx, mcp_ctx, kind, noun, raw, note, idempotency_key, _serialize_change, dedupe=None
    )


@agent_tool()
def propose_option_feature(
    ctx,
    mcp_ctx: Context,
    source_type: str = "",
    source_id: int | None = None,
    name: str = "",
    level: int = 1,
    description: str = "",
    sort_order: int | None = None,
    is_active: bool = True,
    grants_skills: list[str] | None = None,
    grants_saves: list[str] | None = None,
    choice_kind: str = "",
    choice_count: int = 0,
    choice_from: list[str] | None = None,
    options: list[dict[str, Any]] | None = None,
    class_role: str = "any",
    uses_kind: str = "",
    uses_count: int = 0,
    uses_ability: str = "",
    recharge: str = "",
    recharge_dice: str = "",
    level_table: dict[str, Any] | None = None,
    effects: list[dict[str, Any]] | None = None,
    edition: str | None = None,
    note: str = "",
    idempotency_key: str = "",
    formulas: list[dict[str, Any]] | None = None,
    grants_tools: list[str] | None = None,
    spells: list[dict[str, Any]] | None = None,
    restore_with: dict[str, Any] | None = None,
    resource: str = "",
    state_name: str | None = None,
    choice_timing: str | None = None,
    choice_count_kind: str = "fixed",
) -> dict[str, Any]:
    """Propose a new feature of a species, class, subclass or background.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    `source_type` is species, classes, subclasses or backgrounds. `source_id`
    is the id of that source (list_character_options, list_subclasses). The
    name has at most 80 characters. `level` is 1 to 20. The description has at
    most 4000 characters. `grants_skills` and `grants_saves` list skill keys and save (ability) keys
    the feature gives. `grants_tools` lists the tool proficiency keys it gives.
    `choice_kind` is blank (no choice), skill, expertise, tool, skill_tool,
    feat, option, subclass or mastery. With `choice_count_kind` fixed,
    `choice_count` is how many picks (0 to 10). With table, set `choice_count`
    to 0 and supply a `level_table`. The count comes from the first level table
    column at the class level. Its values must be whole numbers from 0 to 10.
    `choice_from` holds skill keys for skill and expertise, tool keys for tool,
    skill and tool keys for skill_tool, feat categories for feat, and weapon
    category keys for mastery (simple_melee, simple_ranged, martial_melee,
    martial_ranged). It is empty for option and subclass. Empty means any.
    A tool or skill_tool pick adds a tool proficiency to the sheet.
    For subclass and species features, `spells` takes up to 40 grants with
    spell_id, level, always_prepared and option. Level defaults to the feature
    level and always_prepared defaults to true (a species grant is always
    prepared). `option` is the name of one of this feature's options: the spell
    is then granted only to a character who picked that option.

    `options` is a list of {name, description} for choice_kind option.
    `class_role` is any, first (first class only) or added (added by
    multiclassing). It is only allowed on a class feature.
    `uses_kind` is blank (no uses), fixed, proficiency (the proficiency bonus),
    ability (an ability modifier, at least 1) or table (the first level table
    column, 0 to 30 or Unlimited, at the class level). `uses_count` is 1 to 20 for
    fixed and 0 for the others. `uses_ability` is an ability key and only for
    kind ability. `recharge` is blank, short, long, short_or_long, short_one, dawn or long_dice.
    `recharge_dice` is dice such as 1d4 and only with long_dice: the use comes back after that
    many long rests.
    `restore_with` needs uses. Pass {"kind": "spell_slot", "min_level": 2}
    for a spell slot of level 2 or higher (set 1 to 9), or {"kind": "pact_slot"}
    for a Pact Magic slot. Pass {"kind": "resource", "resource": "sorcery_points",
    "amount": 5} to spend a named class pool (1 to 30, excluding the feature's own pool).
    Omit it or pass {} for no cost.
    `resource` names a class pool and needs uses: channel_divinity,
    bardic_inspiration, rage, wild_shape, focus_points, sorcery_points,
    psionic_energy_dice or healing_light. Blank is no pool.
    `level_table` is {} for none, else {"columns": [names], "rows": [{"level":
    n, "values": [text]}]}: 1 to 12 columns with unique names of 1 to 30 chars,
    1 to 20 rows with levels 1 to 20 that rise, and one text value of 0 to 20
    chars per column.
    `formulas` is a list of up to four objects with name (1 to 30 characters),
    per_level (0 to 10), divisor (1 to 10, default 1), and ability (an ability
    key or blank, default blank). Names must be unique across formulas and
    table columns. Use a positive per_level or an ability key. Each value is
    level times per_level divided by divisor, rounded down, plus the ability
    modifier if supplied. The minimum value is 0.
    character_options.rules.validate_feature is the shared check.

    For a new subclass, nest its features in propose_subclass. For many features
    of existing sources, use propose_bundle `features`: each call here is one
    pending proposal and counts toward the cap of 20.

    `effects` lists what the feature does to sheet numbers; see effects_rule in
    describe_mcp topic character_build. Each option may hold `effects`. Left
    out on an update, the effects and the option effects stay.

    `state_name` names a state the feature can be in, such as Shifted,
    Withdrawn or Revealed (30 chars). A `while_on` effect on an option needs
    it. Left out, none is set.
    `choice_timing` says when a pick is made: build (at character build),
    use (again at each use) or long_rest (again after each long rest). Only the choice
    kinds option, skill, expertise, tool and skill_tool may use another
    timing than build.

    `edition` is 2014, 2024 or both ("" is both). Names clash only within an
    edition. The source must cover the edition: a 2024 source takes only 2024
    features. Left out, the feature takes its source's edition.

    Limits: name 80 chars, description 4000 chars, option description 1000
    chars, note 2000 chars, idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "option_feature_create",
        "feature",
        {
            "source_type": source_type,
            "source_id": source_id,
            "name": name,
            "level": level,
            "description": description,
            "sort_order": sort_order,
            "is_active": is_active,
            "grants_skills": grants_skills,
            "grants_saves": grants_saves,
            "choice_kind": choice_kind,
            "choice_count": choice_count,
            "choice_count_kind": choice_count_kind,
            "choice_from": choice_from,
            "options": options,
            "class_role": class_role,
            "uses_kind": uses_kind,
            "uses_count": uses_count,
            "uses_ability": uses_ability,
            "recharge": recharge,
            "recharge_dice": recharge_dice,
            "level_table": level_table,
            "restore_with": restore_with,
            "resource": resource,
            "formulas": formulas,
            "grants_tools": grants_tools,
            "spells": spells,
            "effects": effects,
            "edition": edition,
            "state_name": state_name,
            "choice_timing": choice_timing,
        },
        note,
        idempotency_key,
    )


@agent_tool()
def propose_option_feature_update(
    ctx,
    mcp_ctx: Context,
    feature_id: int | None = None,
    name: str | None = None,
    level: int | None = None,
    description: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
    grants_skills: list[str] | None = None,
    grants_saves: list[str] | None = None,
    choice_kind: str | None = None,
    choice_count: int | None = None,
    choice_from: list[str] | None = None,
    options: list[dict[str, Any]] | None = None,
    class_role: str | None = None,
    uses_kind: str | None = None,
    uses_count: int | None = None,
    uses_ability: str | None = None,
    recharge: str | None = None,
    recharge_dice: str | None = None,
    level_table: dict[str, Any] | None = None,
    effects: list[dict[str, Any]] | None = None,
    edition: str | None = None,
    note: str = "",
    idempotency_key: str = "",
    formulas: list[dict[str, Any]] | None = None,
    grants_tools: list[str] | None = None,
    spells: list[dict[str, Any]] | None = None,
    restore_with: dict[str, Any] | None = None,
    resource: str | None = None,
    state_name: str | None = None,
    choice_timing: str | None = None,
    choice_count_kind: str | None = None,
) -> dict[str, Any]:
    """Propose a change to a feature.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    Name the feature by `feature_id` (from list_option_features). It cannot
    move to another source. Send only what changes. `options` replaces the whole
    list: options match by name, ignoring case, and an option left out is
    deactivated, never deleted. Send `is_active` false to deactivate the
    feature. `grants_skills` and `grants_saves` list skill keys and save (ability) keys
    the feature gives. `grants_tools` lists the tool proficiency keys it gives.
    `choice_kind` is blank (no choice), skill, expertise, tool, skill_tool,
    feat, option, subclass or mastery. With `choice_count_kind` fixed,
    `choice_count` is how many picks (0 to 10). With table, set `choice_count`
    to 0 and supply a `level_table`. The count comes from the first level table
    column at the class level. Its values must be whole numbers from 0 to 10.
    `choice_from` holds skill keys for skill and expertise, tool keys for tool,
    skill and tool keys for skill_tool, feat categories for feat, and weapon
    category keys for mastery (simple_melee, simple_ranged, martial_melee,
    martial_ranged). It is empty for option and subclass. Empty means any.
    A tool or skill_tool pick adds a tool proficiency to the sheet.
    For subclass and species features, `spells` replaces the whole grant list,
    option grants included. Omit it to keep the grants or send [] to clear
    them. Each grant takes spell_id, level (defaults to the feature level),
    always_prepared (defaults to true) and option (the name of one of the
    feature's options after this change, or omitted for a grant to everyone).

    `options` is a list of {name, description} for choice_kind option.
    `class_role` is any, first (first class only) or added (added by
    multiclassing). It is only allowed on a class feature.
    `uses_kind` is blank (no uses), fixed, proficiency (the proficiency bonus),
    ability (an ability modifier, at least 1) or table (the first level table
    column, 0 to 30 or Unlimited, at the class level). `uses_count` is 1 to 20 for
    fixed and 0 for the others. `uses_ability` is an ability key and only for
    kind ability. `recharge` is blank, short, long, short_or_long, short_one, dawn or long_dice.
    `recharge_dice` is dice such as 1d4 and only with long_dice: the use comes back after that
    many long rests. To change recharge away from long_dice, send recharge_dice as "".
    `restore_with` needs uses. Pass {"kind": "spell_slot", "min_level": 2}
    for a spell slot of level 2 or higher (set 1 to 9), or {"kind": "pact_slot"}
    for a Pact Magic slot. Pass {"kind": "resource", "resource": "sorcery_points",
    "amount": 5} to spend a named class pool (1 to 30, excluding the feature's own pool).
    Pass {} to clear it. Omission keeps the current cost.
    `resource` names a class pool and needs uses: channel_divinity,
    bardic_inspiration, rage, wild_shape, focus_points, sorcery_points,
    psionic_energy_dice or healing_light. Blank is no pool.
    `level_table` is {} for none, else {"columns": [names], "rows": [{"level":
    n, "values": [text]}]}: 1 to 12 columns with unique names of 1 to 30 chars,
    1 to 20 rows with levels 1 to 20 that rise, and one text value of 0 to 20
    chars per column. Send {} to clear the table.
    `formulas` is a list of up to four objects with name (1 to 30 characters),
    per_level (0 to 10), divisor (1 to 10, default 1), and ability (an ability
    key or blank, default blank). Names must be unique across formulas and
    table columns. Use a positive per_level or an ability key. Each value is
    level times per_level divided by divisor, rounded down, plus the ability
    modifier if supplied. The minimum value is 0.
    Omit formulas or grants_tools to keep them or send [] to clear them.
    character_options.rules.validate_feature is the shared check.

    `effects` lists what the feature does to sheet numbers; see effects_rule in
    describe_mcp topic character_build. Each option may hold `effects`. Left
    out on an update, the effects and the option effects stay.

    `state_name` names a state the feature can be in, such as Shifted,
    Withdrawn or Revealed (30 chars). A `while_on` effect on an option needs
    it. Send "" to clear it.
    `choice_timing` says when a pick is made: build (at character build),
    use (again at each use) or long_rest (again after each long rest). Only the choice
    kinds option, skill, expertise, tool and skill_tool may use another
    timing than build.

    `edition` is 2014, 2024 or both ("" is both). Names clash only within an
    edition. The source must cover the edition: a 2024 source takes only 2024
    features. Left out, it keeps its edition. A change that hides the
    feature from characters who picked it is allowed; the review page warns.

    Limits: name 80 chars, description 4000 chars, option description 1000
    chars, note 2000 chars, idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "option_feature_update",
        "feature",
        {
            "feature_id": feature_id,
            "name": name,
            "level": level,
            "description": description,
            "sort_order": sort_order,
            "is_active": is_active,
            "grants_skills": grants_skills,
            "grants_saves": grants_saves,
            "choice_kind": choice_kind,
            "choice_count": choice_count,
            "choice_count_kind": choice_count_kind,
            "choice_from": choice_from,
            "options": options,
            "class_role": class_role,
            "uses_kind": uses_kind,
            "uses_count": uses_count,
            "uses_ability": uses_ability,
            "recharge": recharge,
            "recharge_dice": recharge_dice,
            "level_table": level_table,
            "restore_with": restore_with,
            "resource": resource,
            "formulas": formulas,
            "grants_tools": grants_tools,
            "spells": spells,
            "effects": effects,
            "edition": edition,
            "state_name": state_name,
            "choice_timing": choice_timing,
        },
        note,
        idempotency_key,
    )
