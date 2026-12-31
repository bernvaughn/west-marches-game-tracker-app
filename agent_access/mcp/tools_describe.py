"""Agent tool: describe the MCP server's tools, kinds, limits and allowed values.

Read only. Club scoped (but returns the same data for any club).
"""

from typing import Any

from asgiref.sync import async_to_sync
from django.conf import settings
from mcp.server.mcpserver.exceptions import ToolError

from accounts.features import FEATURES_BY_KEY
from agent_access.change_kinds import all_kinds, bundle, feature_off_message
from agent_access.field_help import field_unit
from agent_access.mcp.limits import (
    COIN_UNIT_SENTENCE,
    ENCHANTED_ITEM_RULE,
    ENCHANTMENT_KIND_TOOLS,
    ENCHANTMENT_READ_TOOLS,
    ENCHANTMENT_RULE,
    ENCHANTMENT_SHOP_RULE,
    ENCHANTMENT_TAG_RULE,
    ENCHANTMENT_TEMP_ID_RULE,
    FIELD_LIMITS,
    LEAVES_BEHIND_RULE,
    LIMITS,
    MAGIC_BANDS,
    MAX_CHOICE_GROUP,
    MAX_CHOICE_LABEL,
    MAX_ENCHANTMENT_LINES,
    MAX_LINE_QUANTITY,
    MAX_NAME,
    MAX_OPTION_NAME,
    MAX_SPELL_CLASSES,
    MAX_SPELL_DESCRIPTION,
    MAX_SPELL_SCALING_TEXT,
    MAX_STARTING_LINES,
    MAX_SUBCLASS_FEATURES,
    PLAYER_ENCHANTING_RULE,
    STACKED_PRICE_RULE,
    STARTING_EQUIPMENT_RULE,
    STARTING_KIND_TOOLS,
    STARTING_LEVEL_MAX,
    STARTING_LEVEL_MIN,
    STARTING_READ_TOOL,
    STARTING_TABLES_RULE,
    WEIGHT_FIELDS_RULE,
)
from agent_access.mcp.server import agent_tool, server, tool_refusal
from agent_access.mcp.tools_features import ROUTING_RULE
from character_options import effects as effect_rules
from character_options import rules
from spells.models import DAMAGE_TYPES, SCHOOLS

CHANGELOG_RULE = (
    "Call list_changelog with since set to the last app_version you saw to learn "
    "what is new. An entry's agent_tools and agent_fields name the tools and fields "
    "that changed."
)

OPTION_NAME_TOOLS = ("propose_character_option", "propose_character_option_update")

CHARACTER_OPTIONS_RULE = (
    "Character options are species, classes and backgrounds. Use list_character_options "
    "to read them and their ids. A name has at most 60 characters and is unique per "
    "club and type, ignoring case. Sort order is a whole number. A proposal can add "
    "an option, rename it, change its sort order, deactivate it or reactivate it. "
    "No tool deletes an option. Only a club admin's connection may propose these "
    "changes, and nothing applies until a club admin approves. Undo restores the "
    "earlier state. A new class also gets the feature '<Class> Subclass' at level 3 "
    "with a subclass choice. Undo of the class removes it. A class has a hit_die of "
    "6, 8, 10 or 12, or null when not set. A proposal can set or clear it; species "
    "and backgrounds refuse it. A species has speed (walking feet), sizes (tiny, small, "
    "medium, large) and speeds (swim, fly, climb); a proposal can set or clear them, and "
    "classes and backgrounds refuse them. A species also has a usual height in whole "
    "inches (usual_height_min_in, usual_height_max_in, 1 to 360) and a usual weight in "
    "whole pounds (usual_weight_min_lb, usual_weight_max_lb, 1 to 5000), US units only. "
    "Give both ends of a pair or neither; the lowest must not be above the highest; "
    '"" clears a value. A background has idea prompts (personality_traits_prompts, '
    "ideals_prompts, bonds_prompts, flaws_prompts), each a list of at most 5 prompts of "
    "200 characters or fewer; [] clears the field. Send only what changes. Other types "
    "refuse these fields. list_character_options returns the ranges on species rows, "
    "and the prompts only when option_type is backgrounds."
)


# Per tool field limits that differ from the shared FIELD_LIMITS: (tool, field) -> (key, value).
BUILD_FIELD_LIMITS = {
    **{
        (tool, "name"): ("max_subclass_feat_name", MAX_OPTION_NAME)
        for tool in (
            "propose_subclass",
            "propose_subclass_update",
            "propose_feat",
            "propose_feat_update",
        )
    },
    **{
        (tool, "name"): ("max_feature_name", rules.FEATURE_NAME_MAX)
        for tool in ("propose_option_feature", "propose_option_feature_update")
    },
    **{
        (tool, "description"): ("max_build_description", rules.DESCRIPTION_MAX)
        for tool in (
            "propose_subclass",
            "propose_subclass_update",
            "propose_feat",
            "propose_feat_update",
            "propose_option_feature",
            "propose_option_feature_update",
        )
    },
}

# Enchantment field limits: (tool, field) -> (key, value).
ENCHANTMENT_FIELD_LIMITS = {
    **{
        (tool, "name_pattern"): ("max_name", MAX_NAME)
        for tool in ("propose_enchantment", "propose_enchantment_update")
    },
    **{
        (tool, "choice_label"): ("max_choice_label", MAX_CHOICE_LABEL)
        for tool in ("propose_enchantment", "propose_enchantment_update")
    },
    ("propose_enchanted_item", "choice"): ("max_name", MAX_NAME),
    ("propose_shop_stock", "enchantment_lines"): ("max_enchantment_lines", MAX_ENCHANTMENT_LINES),
}
BUILD_FIELD_LIMITS = {**BUILD_FIELD_LIMITS, **ENCHANTMENT_FIELD_LIMITS}
for _spell_tool in ("propose_spell", "propose_spell_update"):
    BUILD_FIELD_LIMITS[(_spell_tool, "name")] = ("max_subclass_feat_name", MAX_OPTION_NAME)
    BUILD_FIELD_LIMITS[(_spell_tool, "description")] = (
        "max_spell_description",
        MAX_SPELL_DESCRIPTION,
    )
BUILD_FIELD_LIMITS[("propose_subclass", "features")] = (
    "max_subclass_features",
    MAX_SUBCLASS_FEATURES,
)


def _effects_rule() -> str:
    targets = ", ".join(
        f"{key} ({', '.join(sorted(t.keys))})" if t.keys else key
        for key, t in effect_rules.TARGETS.items()
    )
    amounts = ", ".join(key for key, _label in effect_rules.AMOUNTS)
    conditions = ", ".join(key for key, _label in effect_rules.CONDITIONS)
    return (
        f"Feats, features and options take up to {effect_rules.EFFECTS_MAX} effects in `effects`. "
        "Each is {id, target, key, amount, value, ability, cap, condition, with_save}. "
        f"target is one of: {targets}. "
        f"amount is one of: {amounts}. "
        f"value is a whole number from {effect_rules.VALUE_MIN} to {effect_rules.VALUE_MAX}, "
        "used by fixed, per_level and per_class_level. "
        "The speed target adds feet to walking Speed. It takes fixed (value -120 to 120) or "
        "level_table (a feature only, value 0: the first number of the level table), no key, "
        "not while_on. "
        'Example: {"target":"speed","amount":"level_table","condition":"no_armor_no_shield"}. '
        f"cap is {effect_rules.CAP_MIN} to {effect_rules.CAP_MAX}, only on an ability. "
        f"condition is one of: {conditions}. "
        "Omit id to generate it. proficient grants a skill, save, weapon_training or "
        'armor_training. For all skills use {"target":"skill","key":"all","amount":"proficient"}. '
        "expertise applies only to skills. "
        '{"target":"skill","key":"all","amount":"half_proficiency"} (always, value 0) '
        "adds half the Proficiency Bonus, rounded down, to skills without proficiency "
        "and to initiative under 2014 rules. "
        "proficient_or_expertise (skill only, value 0, no while_on or key all) gives "
        "proficiency, or Expertise if already proficient. Example: "
        '{"target":"skill","key":"choice","choose":{"count":1,"from":["arcana","history"],'
        '"same_max":1},"amount":"proficient_or_expertise"}. '
        "advantage is for initiative only (value 0, always). "
        'A player choice has key "choice" and a `choose` of {count, from, same_max}: '
        f"count is 1 to {effect_rules.CHOOSE_COUNT_MAX}, and `from` is empty for any. "
        "A feature with a choice_kind cannot hold one. "
        "A condition other than always waits for worn armor. "
        "On update, left out keeps effects (a feature option too); send [] to clear. "
        "with_save true gives the chosen ability's save proficiency, only on an ability "
        "choice with amount fixed, count 1 and condition always. Example, Resilient: "
        '{"target":"ability","key":"choice","choose":{"count":1,"from":[],"same_max":1},'
        '"amount":"fixed","value":1,"cap":20,"with_save":true}. '
        "target ac_base uses 10 + Dex plus a fixed or ability_mod amount. "
        f"flat_base (value 1 to {effect_rules.VALUE_MAX}) sets the whole base. "
        "base_ability (same value, plus an ability) sets value + that modifier. "
        "Neither adds Dex. Conditions: no_armor, no_armor_no_shield, "
        "light_or_no_armor_no_shield. "
        'Example: {"target":"ac_base","amount":"flat_base",'
        '"value":17,"condition":"no_armor"}. '
        "target spellcasting gives a casting ability as its key and takes only the amounts "
        "full_caster, half_caster, third_caster, pact_magic or no_slots. Example, Wizard: "
        '{"target":"spellcasting","key":"intelligence","amount":"full_caster"}. '
        "The target resistance takes a damage type key, amount resistance, "
        "value 0 and condition always, as in "
        '{"target":"resistance","key":"fire","amount":"resistance"}. '
        "The target temp_hp is for a feature only, with condition always. Use amount "
        f"proficiency_times with value 1 to {effect_rules.PROFICIENCY_TIMES_MAX} for the "
        "proficiency bonus times the value, or fixed with value 1 to "
        f"{effect_rules.TEMP_HP_FIXED_MAX}. "
        'Example, Shifting: {"target":"temp_hp","amount":"proficiency_times","value":2}. '
        "attack adds a fixed bonus to melee or ranged attacks (always). Archery: "
        '{"target":"attack","key":"ranged","amount":"fixed","value":2}. '
        "The target weapon_training takes a weapon key, amount proficient, condition "
        "always. When the starting class has one, only the listed weapons get the proficiency "
        'bonus on an attack row. Example: {"target":"weapon_training","key":"martial",'
        '"amount":"proficient","value":0}. '
        "The target armor_training takes the key light, medium, heavy or shield, amount "
        'proficient, condition always. Example: {"target":"armor_training","key":"medium",'
        '"amount":"proficient"}. '
        "get_character build.sheet_numbers shows the worked numbers, and "
        "build.pending_parts lists choices still to make. "
        "Passive Perception is 10 + the worked Perception skill. "
        "A number row has advantage true when a counted line gives it."
    )


EFFECTS_RULE = _effects_rule()

SPELLS_RULE = (
    "Spells are the club's spell records. Read them with list_spells (filters level, "
    "school, class_id or class_name, edition, active_only and name text; paged) and "
    "get_spell (every field, the scaling table and text, and the SRD credit of an SRD "
    "spell). propose_spell and propose_spell_update add and change a spell; only a club "
    "admin's connection may propose them, and nothing applies until a club admin "
    "approves. No tool deletes: set is_active false to turn a spell off. Only name and "
    "level are required. Level is 0 to 9; level 0 is a cantrip. "
    f"The name has at most {MAX_OPTION_NAME} characters and is unique per club within an "
    f"edition, ignoring case. The description has at most {MAX_SPELL_DESCRIPTION} and "
    f"scaling_text {MAX_SPELL_SCALING_TEXT}. casting_time 200, range 100, material 300 "
    "and duration 100 characters. school is one of "
    + ", ".join(key for key, _label in SCHOOLS)
    + ". attack is melee or ranged. save_ability is an ability key such as dexterity. "
    "damage_type is one of "
    + ", ".join(key for key, _label in DAMAGE_TYPES)
    + ". damage_dice reads like 8d6 or 2d8+3: 1 to 40 dice of d4, d6, d8, d10, d12, d20 "
    "or d100 and a bonus up to 99. verbal, somatic, concentration and ritual are true "
    f"or false. `classes` is a list of at most {MAX_SPELL_CLASSES} class ids or names; "
    "a class must already exist, so a class made in the same bundle cannot be named. "
    "scaling_by is character_level or slot_level. scaling_table has the shape of a "
    "feature level_table: {columns, rows:[{level, values}]}, and needs scaling_by. "
    "edition is 2014, 2024 or both; left out, a new spell is for both. A both spell "
    "clashes with every edition. Undo is refused once a character picked the spell. "
    "An update of an SRD spell marks it edited. get_character build.spellcasting shows "
    "each source's spell attack, save DC, counts, picks, granted spells and list_class_id. "
    "A subclass can use another class's list and grant spells from a class level. "
    "Always prepared grants are automatic and use no prepared slots. Other grants add options "
    "for the player to pick. The block also shows spell slots. No tool "
    "picks spells for a player; the player does that on the site."
)

CHARACTER_BUILD_RULE = (
    "Subclasses, feats and features build a character. Read them with list_subclasses, "
    "list_feats and list_option_features. Set spell_list_class_id to borrow another class's "
    "spell list. Subclass and species features take spells with spell_id, level and "
    "always_prepared. A grant may name one of the feature's options in option, for example "
    '{"spell_id": 12, "level": 1, "option": "Fire"} on Elemental Lineage, so only a '
    "character with that option gets the spell. A species grant is always prepared. "
    "Always prepared grants use no space in the prepared limit. Other grants expand the list. "
    "A subclass or feat name has at most 60 "
    f"characters. A feature or feature option name has at most {rules.FEATURE_NAME_MAX}. "
    f"A description has at most {rules.DESCRIPTION_MAX}, an option description "
    f"{rules.OPTION_DESCRIPTION_MAX} and a prerequisite {rules.PREREQUISITE_MAX}. "
    f"A feature level is {rules.LEVEL_MIN} to {rules.LEVEL_MAX} and choice_count is 0 to "
    f"{rules.CHOICE_COUNT_MAX}. The choice kinds are skill, expertise, tool, skill_tool, "
    "feat, option, subclass and mastery. choice_from holds skill keys for skill and expertise, "
    "tool keys for tool, skill and tool keys for skill_tool, feat categories for feat, "
    "and weapon category keys for mastery (simple_melee, simple_ranged, martial_melee, "
    "martial_ranged). It is empty for option and subclass. Empty means any. "
    "choice_count_kind defaults to fixed. With table, the pick count comes from the first "
    "level table column at the class level and choice_count is 0. "
    "A subclass choice is only on a class feature, and a class has one active "
    "subclass choice. list_option_features returns subclasses for it, so a description "
    "need not name them. options replaces the whole list of a feature. "
    "Each row has an edition: empty means both editions, else 2014 or 2024. A 2014 "
    "and a 2024 row can share a name. An agent sets edition 2014, 2024 or both. Left out, "
    "a new subclass, feat or option is for both editions, a new feature takes its "
    "source's edition, and an update keeps the edition. A both row clashes with every "
    "edition. A subclass or feature must have an edition its source covers. "
    "propose_subclass takes up to "
    f"{MAX_SUBCLASS_FEATURES} features in one proposal. "
    "Send a whole subclass as one propose_subclass, with its features and their "
    "options nested. Send several subclasses in one propose_bundle subclasses list. "
    "One propose_option_feature per feature makes one pending proposal each, and each "
    "kind has a cap of 20 per connection. A bundle counts as one. "
    "A first subclass of a class with no subclass choice adds that feature too. A "
    "character sees the choice only when the class has an active subclass for the "
    "character's edition. "
    f"A feature can have uses: uses_kind is fixed ({rules.USES_MAX} at most), "
    "proficiency, ability (with an uses_ability) or table (the first level table column "
    "at the class level), and recharge is short, long, "
    "short_or_long, short_one, dawn or long_dice. long_dice needs recharge_dice, such as 1d4: the "
    "use comes back after that many long rests. "
    "With uses, set restore_with to a spell_slot with min_level "
    "from 1 to 9, a pact_slot, or a resource with a pool key and an amount from 1 to 30. "
    "A resource names a class pool, such as rage or "
    "sorcery_points, and needs uses. level_table has columns and rows of text values by "
    f"level: {rules.TABLE_COLUMNS_MAX} columns, {rules.TABLE_ROWS_MAX} rows, a column "
    f"name of {rules.TABLE_COLUMN_NAME_MAX} characters and a value of "
    f"{rules.TABLE_VALUE_MAX}. get_character gives uses_text and level_values. "
    "The grants_tools field lists tool proficiency keys on feature proposals and "
    f"list_option_features rows, using these keys: {', '.join(key for key, _ in rules.TOOLS)}. "
    "Agents can propose formulas, and list_option_features returns formulas. "
    "Only a club admin's connection may propose these changes. No tool deletes: "
    "set is_active false to deactivate. Nothing applies until a club admin approves. "
    "get_character build.abilities shows how the base ability scores were made and "
    "the latest roll. whoami ability_rules shows the club's methods, point buy "
    "budget and roll formula. No tool rolls or assigns ability scores; the player "
    "does that on the site. get_character build.hit_points shows the club rule, each "
    "class level with its die, method and value, the pending levels and whether a "
    "hand-entered max HP is in use. No tool chooses or rolls hit points; the player "
    "does that on the site."
)


def _is_int_value(value: Any) -> bool:
    """Return True if value is an int (not bool, not list, not tuple, not dict)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _resolved_subschemas(schema: Any, defs: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten a JSON schema into the subschemas that carry its types.

    A field schema is either a plain schema (with `type`), a union
    (`anyOf`/`oneOf`, used for optional fields), or empty. `$ref` entries are
    resolved through the tool schema's `$defs` when possible.
    """
    if not isinstance(schema, dict):
        return [{}]
    subs: list[dict[str, Any]] = []
    if "type" in schema:
        subs.append(schema)
    for combiner in ("anyOf", "oneOf"):
        for sub in schema.get(combiner) or []:
            if isinstance(sub, dict):
                subs.append(sub)
    if not subs:
        subs.append(schema)
    resolved: list[dict[str, Any]] = []
    for sub in subs:
        ref = sub.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            target = defs.get(ref.rsplit("/", 1)[-1])
            if isinstance(target, dict):
                sub = target
        resolved.append(sub)
    return resolved


def _object_fields(schema: Any, defs: dict[str, Any], depth: int) -> list[dict[str, Any]]:
    """List the keys of an object schema: name, type, required, description."""
    for sub in _resolved_subschemas(schema, defs):
        props = sub.get("properties")
        if not isinstance(props, dict) or not props:
            continue
        required = set(sub.get("required") or [])
        out = []
        for key, prop in props.items():
            entry = {"name": key, **_describe_type(prop, defs, depth + 1)}
            entry = {
                k: entry[k] for k in ("name", "type", "items_type", "items_fields") if k in entry
            }
            entry["required"] = key in required
            desc = _resolved_description(prop, defs)
            if desc:
                entry["description"] = desc
            out.append(entry)
        return out
    return []


def _resolved_description(prop: Any, defs: dict[str, Any]) -> str:
    if isinstance(prop, dict) and prop.get("description"):
        return str(prop["description"])
    return ""


def _describe_type(
    schema: Any, defs: dict[str, Any] | None = None, depth: int = 0
) -> dict[str, Any]:
    """Describe a JSON schema field's real type(s) for describe_mcp.

    Returns:
    - type: one string — the schema's own type, "|"-joined in schema order for a
      union (for example "integer|string"), or "any" when the schema sets no type.
      Never defaults to "string".
    - types: the list of non-null types found.
    - nullable: True when the schema allows null.
    - items_type / items_nullable: for arrays, the same rules applied to the
      items schema ("any" when items is {}).
    """
    defs = defs or {}
    types: list[str] = []
    nullable = False
    array_sub: dict[str, Any] | None = None
    for sub in _resolved_subschemas(schema, defs):
        raw_type = sub.get("type")
        candidates = raw_type if isinstance(raw_type, list) else [raw_type]
        candidates = [c for c in candidates if isinstance(c, str)]
        if not candidates:
            candidates = ["any"]
        for candidate in candidates:
            if candidate == "null":
                nullable = True
            elif candidate not in types:
                types.append(candidate)
        if "array" in types and array_sub is None and isinstance(sub.get("items"), dict):
            array_sub = sub
    if not types:
        types = ["any"]
    info: dict[str, Any] = {
        "type": "|".join(types),
        "types": types,
        "nullable": nullable,
    }
    if array_sub is not None:
        items_info = _describe_type(array_sub["items"], defs, depth + 1)
        info["items_type"] = items_info["type"]
        info["items_nullable"] = items_info["nullable"]
        fields = _object_fields(array_sub["items"], defs, depth) if depth < 2 else []
        if fields:
            info["items_fields"] = fields
    return info


GOAL_RULE = (
    "Club goals (list_goals, get_goal). status is open, finished or closed; list_goals "
    "also takes all. percent is the mean of each need's percent, each capped at 100. "
    "needs lists coins, items and downtime points: needed, given, remaining, met. "
    "opened_rewards are the shops, quests, downtime actions and map locations that "
    "the goal has opened. A planned reward is a reward that a GM set up ahead. It "
    "stays hidden and opens when the goal finishes. planned_rewards shows only on a "
    "club admin or GM connection; for other connections the key is absent. "
    "propose_goal and propose_goal_update file a pending change. Give a planned reward "
    "by id, by name, or by ref inside a bundle. Planned rewards stay hidden and open "
    "by themselves when the goal finishes."
)

PARCEL_RULE = (
    "Loot parcels (list_parcels, propose_parcel, propose_parcel_update, "
    "propose_parcel_placement). Only a GM or club admin connection can use them; a "
    "player connection is refused. A parcel is coins (in copper) and items. Its kind is "
    "each (every character gets it) or shared (the table divides it). One-time means a "
    "table can give it out once. A parcel can sit at a map location. Each tool files a "
    "pending change; a GM or club admin approves it on the site and nothing changes "
    "before that. propose_parcel_placement sets only the location. It shares a pending "
    "slot with propose_parcel_update for the same parcel. lines replaces the whole item "
    "list. A parcel that was given out cannot change."
)

ADVENTURE_RULE = (
    "propose_downtime_action and propose_downtime_action_update accept an optional "
    "adventure: {prompts: [{key, text, choices: [{label, hint, gate, goes_to}]}]}. "
    "The first prompt is the root. key is a local name used by goes_to. goes_to is "
    '{"prompt": key} or {"outcome": {"entries": [...]}}. An outcome entry has label, '
    "weight (relative chance, 1 or more), coins (copper), items [{item_id, quantity}], "
    "`flavour` (optional, up to 200 characters) and shown (default true; false hides it from "
    "non-admin readers). A choice has at "
    "most one gate: {item_id}, {tag} or {ability, min 1 to 30}. Limits: 4 prompts per "
    "path, 6 choices per prompt, 25 entries per outcome. No loops or merged paths. "
    "Every problem is listed at once by validate and by the proposal refusal. An "
    "adventure cannot be combined with plain entries. On update, omit adventure to "
    "keep the tree. In propose_bundle, a gate or reward item may use item_ref (the "
    "temp_id of a new item) instead of item_id. get_downtime_action returns the tree; "
    "secret entries appear only for club admins."
)


def describe_all(ctx) -> dict[str, Any]:
    """Return the whole description. The index, topics and tools slice this."""
    # 1. Tools from the MCP server registry. Tools whose feature is off for
    # this club are hidden here (the call-time gate in agent_tool refuses
    # them too).
    tools = async_to_sync(server.list_tools)()
    tools_out = []
    for tool in tools:
        name = getattr(tool, "name", "")
        if tool_refusal(ctx, name) is not None:
            continue
        # tool is a Tool object with name, description, input_schema
        schema = getattr(tool, "input_schema", {}) or {}
        props = schema.get("properties", {}) or {}
        required = set(schema.get("required", []) or [])

        defs = schema.get("$defs") or {}
        fields_out = []
        for field_name, field_schema in props.items():
            field_enum = field_schema.get("enum")
            field_default = field_schema.get("default")
            is_required = field_name in required

            field_info = {
                "name": field_name,
                **_describe_type(field_schema, defs),
                "required": is_required,
            }
            if field_default is not None:
                field_info["default"] = field_default
            if field_enum is not None:
                field_info["enum"] = field_enum

            # Attach limit info if this field is in FIELD_LIMITS
            if field_name in FIELD_LIMITS:
                limit_key = FIELD_LIMITS[field_name]
                if field_name == "name" and name in OPTION_NAME_TOOLS:
                    limit_key = "max_option_name"
                limit_value = LIMITS.get(limit_key)
                if (name, field_name) in BUILD_FIELD_LIMITS:
                    limit_key, limit_value = BUILD_FIELD_LIMITS[(name, field_name)]
                if limit_value is not None:
                    field_info["limit"] = {"key": limit_key, "value": limit_value}
            elif (name, field_name) in BUILD_FIELD_LIMITS:
                limit_key, limit_value = BUILD_FIELD_LIMITS[(name, field_name)]
                field_info["limit"] = {"key": limit_key, "value": limit_value}

            # Attach unit info from field_help UNITS map
            unit = field_unit(field_name)
            if unit:
                field_info["unit"] = unit

            fields_out.append(field_info)

        # Check if tool accepts idempotency_key (has the parameter)
        accepts_idempotency = "idempotency_key" in props

        # Tool read_only comes from the MCP annotations (set by @agent_tool)
        annotations = getattr(tool, "annotations", None)
        read_only = bool(annotations and getattr(annotations, "read_only_hint", False))

        tools_out.append(
            {
                "name": getattr(tool, "name", ""),
                "description": getattr(tool, "description", "") or "",
                "fields": fields_out,
                "accepts_idempotency_key": accepts_idempotency,
                "read_only": read_only,
            }
        )

    # 2. Kinds from the registry. Kinds whose feature is off for this club
    # are hidden here.
    kinds_out = []
    for kind in all_kinds():
        if kind.feature is not None and feature_off_message(ctx.club, kind.feature) is not None:
            continue
        kinds_out.append({"key": kind.key, "label": kind.label})

    # 3. MCP feature flags for the toggled features (shops, quests, downtime).
    # Always present so clients that read them do not break.
    MCP_FEATURES = ("shops", "quests", "downtime", "map", "sessions")
    features_out = []
    off_labels = []
    for key in MCP_FEATURES:
        off_message = feature_off_message(ctx.club, key)
        enabled = off_message is None
        features_out.append({"key": key, "label": FEATURES_BY_KEY[key].label, "enabled": enabled})
        if off_message is not None:
            off_labels.append(FEATURES_BY_KEY[key].label)

    if len(off_labels) == 1:
        features_off_rule = f"{off_labels[0]} is turned off for this club."
    elif off_labels:
        features_off_rule = (
            f"{', '.join(off_labels[:-1])} and {off_labels[-1]} are turned off for this club."
        )
    else:
        features_off_rule = ""

    # 3. Limits and allowed_values split by type
    limits_out = {}
    allowed_values_out = {}
    for key, value in LIMITS.items():
        if _is_int_value(value):
            limits_out[key] = value
        else:
            # Lists, tuples, dicts -> allowed_values
            # Convert tuples to lists for JSON
            if isinstance(value, (tuple, set)):
                allowed_values_out[key] = list(value)
            elif isinstance(value, dict):
                allowed_values_out[key] = {
                    k: (list(v) if isinstance(v, (tuple, set)) else v) for k, v in value.items()
                }
            else:
                allowed_values_out[key] = value

    # 4. Cost rule in words. Dropped when downtime is off for this club
    # (key stays present but empty so clients that read it do not break).
    downtime_off = feature_off_message(ctx.club, "downtime") is not None
    if downtime_off:
        cost_rule = ""
    else:
        cost_rule = (
            "Downtime actions cost a whole number of downtime points (1 or more). "
            'There is no cost unit: no "days" unit, no coin cost, no item cost. '
            "Points are spent at downtime actions; items and coins are spent "
            "elsewhere (quests, shops)."
        )

    # 5. Coin rule in words
    coin_rule = (
        "Coin amounts are stored in copper pieces (cp). "
        "10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50 cp."
    )

    # 6. Coin range rule in words
    coin_range_rule = (
        "A container may carry an optional coin range: coins_min_cp, coins_max_cp, "
        "coins_round_cp, all in copper pieces. 5 gp = 500 cp, 1 pp = 1,000 cp. "
        "A range on a non-container is refused. On update, unset keeps the value "
        "and an explicit blank clears it."
    )

    # 7. Rotation rule in words. Dropped when shops is off for this club
    # (key stays present but empty so clients that read it do not break).
    shops_off = feature_off_message(ctx.club, "shops") is not None
    if shops_off:
        rotation_rule = ""
    else:
        rotation_rule = (
            "A rotation has a name, a start date (start_date) and an optional end date "
            "(end_date), which map to the rotation's open_date and close_date. No end "
            "date means the rotation never closes. At least one shop is required on "
            "create and on update; the shop list replaces the whole list on update. "
            "Shops are named by shop_id, or by shop_ref (a temp id of a shop in the "
            "same bundle) when the rotation is a bundle child. Retire sets the end "
            "date (defaults to today) and never deletes a rotation. Update and retire "
            "name a rotation by rotation_id and are refused if the rotation changed "
            "since the proposal (stale check). Past dates are allowed. In a bundle, "
            "the rotation waits for its shops and a bundle may hold at most one "
            "rotation."
        )

    # 7. Weight rule in words
    weight_rule = (
        "Reward entry weight is a relative chance, not a percent. "
        "Higher weight means proportionally higher chance."
    )

    # 8. Paging rule for the read lists
    paging_rule = (
        "Read lists page with `offset` and `limit`: `offset` defaults to 0, "
        "`limit` defaults to 25 and is capped at 100. A negative offset is "
        "treated as 0. Every read list returns `total` (all rows matching the "
        "filters), `has_more`, and the `offset` and `limit` used. To page to "
        "the end, repeat the call with `offset += limit` until `has_more` is "
        "false."
    )

    # 8. Units dict for common fields
    units = {
        "weight_lb": "pounds",
        "value_cp": "copper",
        "coins": "copper",
        "flat_cp": "copper",
        "coins_cp": "copper",
        "coins_min_cp": "copper",
        "coins_max_cp": "copper",
        "coins_round_cp": "copper",
        "cost": "downtime points",
        "entries[].weight": "relative chance",
        "sell_percent": "percent",
        "buy_percent": "percent",
    }

    # 9. Shop dates rule. Dropped when shops is off for this club
    # (key stays present but empty so clients that read it do not break).
    if shops_off:
        shop_dates_rule = ""
    else:
        shop_dates_rule = (
            "propose_shop and bundle shops accept optional start_date and end_date "
            "(ISO YYYY-MM-DD). When start_date is given, approval creates the shop "
            "plus a one-shop rotation named after the shop, open from start_date "
            "through end_date (inclusive). end_date requires start_date and must "
            "not be before it. With no dates, no rotation is made, so the shop will "
            "not show on the street or agenda until a rotation holds it. "
            "A shop with start_date or end_date must not also appear in the "
            "rotation's shops by shop_ref; the bundle is refused and the message "
            "names both."
        )

    # 10. Shop departments rule. Dropped when shops is off for this club
    # (key stays present but empty so clients that read it do not break).
    if shops_off:
        shop_departments_rule = ""
    else:
        shop_departments_rule = (
            "propose_shop and bundle shops accept an optional ordered departments "
            "list: club item tag names, trimmed and matched case-insensitively, "
            "highest rank first, at most 12. Unknown names, retired tags, repeated "
            "names (including case variants) and more than 12 names are refused. "
            "Nothing changes until a club admin approves the proposal. "
            "propose_bundle shops[*].departments follows the same rules, and "
            "get_shop returns the saved list under departments."
        )

    # 10b. Shop buy list rule. Empty when shops is off.
    if shops_off:
        shop_buy_list_rule = ""
    else:
        shop_buy_list_rule = (
            "A shop has a buy_mode: everything (buys any item), whitelist (buys only "
            "items on its buy list; an empty list buys nothing) or stocked (buys "
            "items in stock plus the buy list). The buy list holds entries "
            '{"item_id": int} or {"tag": "<tag name>"}, each with an optional '
            "buy_percent (0-1000, or null for the shop rate). An item entry beats "
            "a tag entry, which beats a stock line override, which beats the shop "
            "buy_percent. propose_shop and bundle shops take buy_mode and buy_list; "
            "in a bundle an entry may use item_ref for an earlier new item. "
            "propose_shop_stock takes buy_mode and a buy_list of actions "
            "(add, change, remove) keyed by item_id or tag name; lines is "
            "optional but give at least one of lines, buy_mode or buy_list. Bundle "
            "stock cannot change the buy list. get_shop returns buy_mode and "
            "buy_list. Nothing changes until a club admin approves; undo restores "
            "the old mode and list."
        )

    # 11. Starting equipment rule
    starting_equipment_rule = STARTING_EQUIPMENT_RULE

    # 12. Item usage rule
    item_usage_rule = (
        "get_item_usage(item_id) returns a full report of where an item is used: "
        "container loot slots, shop stock, quest requirements/rewards, downtime rewards, "
        "starting equipment lines, plus aggregate counts (characters holding, stalls, "
        "starting requests, magic slots, pending batch lines). Each list is capped at "
        "25 rows with a total count. GM-only unknown slots are hidden for non-GM callers. "
        "propose_item_retire takes an optional replace_with (name, item_id, or "
        "base_item_id with enchantment_id and choice); approval swaps every copy one "
        "for one with no coin change, and undo swaps them back. In a bundle, "
        "item_retires entries may use item_ref, base_item_ref and enchantment_ref in "
        "replace_with. "
        "Warn-only: propose_item_retire and propose_item_update (when renaming) include "
        "a 'warnings' list summarizing references. validate also returns warnings for "
        "these kinds. Admin review page shows a 'Where this item is used' card. "
        "Approval is never blocked; references are not changed automatically."
    )

    # 13. Routing rule for site feedback vs club proposals
    routing_rule = (
        f"{ROUTING_RULE} "
        "Example report_to_site_admins: "
        '"Add a per-option hidden flag to container slots." '
        "Example propose_feature_request: "
        '"Ask the club admins to add a Cloak of Elvenkind to the loot table."'
    )

    # 14. Stacked price rule (value_cp is the price of value_units units)
    price_rule = STACKED_PRICE_RULE

    # 14b. Leaves-behind rule (what an item leaves behind when consumed)
    leaves_behind_rule = LEAVES_BEHIND_RULE

    # 15. What each weight field returned by the item reads means
    weight_fields_rule = WEIGHT_FIELDS_RULE

    # 16. Bundle rule in words
    bundle_rule = (
        "propose_bundle takes one child list of at most 25 children: new_tags (new tags that "
        "items and enchantments in the bundle may use), character_options "
        "(club admin only: new or changed species, classes and backgrounds; a starting "
        "class or background entry in the bundle may name the new option), subclasses, "
        "feats, features and spells (club admin only; a subclass child may hold its own "
        "features, and each feature its options, so one bundle holds up to 25 whole "
        "subclasses), item_retires, "
        "item_updates, items (new items), enchantment_retires, enchantment_updates, "
        "enchantments, enchanted_items, shops, stock, at most one rotation, at most "
        "one downtime action, at most one quest, goals (a goal child may plan the "
        "shop, quest or action of the bundle as a reward by shop_ref, quest_ref or "
        "downtime_action_ref, and one approval creates the goal and its hidden rewards "
        "together), and starting_entries. "
        "A features entry may use source_ref in place of source_id. Use the temp id of a new "
        "subclass, class, species or background in the bundle and match its source_type. "
        "Children apply in order: "
        "new tags, character options, subclasses, feats, features and spells, "
        "item retires, then item updates, then new items, "
        "then enchantment retires, enchantment updates, new enchantments and enchanted items, "
        "then shops, stock, the "
        "rotation, the action, the quest, goals, and starting entries. "
        "Validation checks that a name "
        "freed by an earlier retire or rename can be reused by a later update or new "
        'item: retiring "Rope" and renaming "Hempen rope (50 ft)" to "Rope" in one '
        "bundle validates and approves in one step. Only one update or retire child "
        "may target the same item name. Approving one child alone is refused while a "
        "child it depends on is still pending, and the refusal names that child. "
        "Approval applies all pending children in one transaction; undo reverses them "
        "in reverse order. Each starting_entries entry has kind, optional temp_id, "
        "and the fields for one of the eight starting equipment kinds. Each child "
        "resolves its own template. Class and background entries accept "
        "lines[*].item_ref instead of item_id. Level grants accept top-level "
        "item_ref instead of coin_bag_item_id. These references point to earlier new "
        "items. Starting children cannot overlap in the same template and table."
    )

    adventure_rule = ADVENTURE_RULE
    goal_rule = GOAL_RULE
    parcel_rule = PARCEL_RULE

    # 16. Starting equipment tables
    starting_tables_rule = STARTING_TABLES_RULE

    # Build starting kinds from the registry, mapped to their tools
    starting_kinds = []
    for kind in all_kinds():
        key = kind.key
        if key not in STARTING_KIND_TOOLS:
            continue
        tool_name = STARTING_KIND_TOOLS[key]
        tool = next(
            (t for t in async_to_sync(server.list_tools)() if getattr(t, "name", "") == tool_name),
            None,
        )
        fields = []
        if tool:
            schema = getattr(tool, "input_schema", {}) or {}
            props = schema.get("properties", {}) or {}
            fields = sorted(props.keys())
        starting_kinds.append(
            {
                "key": key,
                "label": kind.label,
                "tool": tool_name,
                "fields": fields,
            }
        )

    starting_equipment_tables = {
        "read_tool": STARTING_READ_TOOL,
        "kinds": starting_kinds,
        "limits": {
            "max_starting_lines": MAX_STARTING_LINES,
            "max_line_quantity": MAX_LINE_QUANTITY,
            "max_choice_group": MAX_CHOICE_GROUP,
            "starting_level_min": STARTING_LEVEL_MIN,
            "starting_level_max": STARTING_LEVEL_MAX,
        },
        "magic_bands": [list(band) for band in MAGIC_BANDS],
        "coin_rule": COIN_UNIT_SENTENCE,
    }

    enchantment_tools = {getattr(t, "name", ""): t for t in async_to_sync(server.list_tools)()}
    enchantment_kinds = []
    for kind in all_kinds():
        if kind.key not in ENCHANTMENT_KIND_TOOLS:
            continue
        tool_name, bundle_key = ENCHANTMENT_KIND_TOOLS[kind.key]
        tool = enchantment_tools.get(tool_name)
        props = (getattr(tool, "input_schema", {}) or {}).get("properties", {}) if tool else {}
        enchantment_kinds.append(
            {
                "key": kind.key,
                "label": kind.label,
                "tool": tool_name,
                "bundle_key": bundle_key,
                "fields": sorted(props.keys()),
            }
        )

    enchantments = {
        "read_tools": list(ENCHANTMENT_READ_TOOLS),
        "kinds": enchantment_kinds,
        "bundle_keys": [bundle_key for _tool, bundle_key in ENCHANTMENT_KIND_TOOLS.values()],
        "bundle_order": list(bundle.FLAT_KEYS),
        "temp_id_families": {
            "enchantment": "enchantments children; named by enchantment_ref",
            "item": "enchanted_items children also join this family; named by item_ref "
            "or base_item_ref",
        },
        "limits": {
            "max_name_pattern": MAX_NAME,
            "max_choice_label": MAX_CHOICE_LABEL,
            "max_choice": MAX_NAME,
            "max_enchantment_lines": MAX_ENCHANTMENT_LINES,
        },
        "coin_rule": COIN_UNIT_SENTENCE,
        "rule": ENCHANTMENT_RULE,
        "enchanted_item_rule": ENCHANTED_ITEM_RULE,
        "shop_rule": "" if shops_off else ENCHANTMENT_SHOP_RULE,
        "temp_id_rule": ENCHANTMENT_TEMP_ID_RULE,
        "tag_rule": ENCHANTMENT_TAG_RULE,
        "player_enchanting_rule": PLAYER_ENCHANTING_RULE,
    }

    return {
        "app_version": settings.APP_VERSION or None,
        "changelog_rule": CHANGELOG_RULE,
        "tools": tools_out,
        "kinds": kinds_out,
        "limits": limits_out,
        "allowed_values": allowed_values_out,
        "features": features_out,
        "features_off_rule": features_off_rule,
        "cost_rule": cost_rule,
        "coin_rule": coin_rule,
        "coin_range_rule": coin_range_rule,
        "rotation_rule": rotation_rule,
        "character_options_rule": CHARACTER_OPTIONS_RULE,
        "character_build_rule": CHARACTER_BUILD_RULE,
        "effects_rule": EFFECTS_RULE,
        "spells_rule": SPELLS_RULE,
        "weight_rule": weight_rule,
        "paging_rule": paging_rule,
        "units": units,
        "shop_dates_rule": shop_dates_rule,
        "shop_departments_rule": shop_departments_rule,
        "shop_buy_list_rule": shop_buy_list_rule,
        "starting_equipment_rule": starting_equipment_rule,
        "item_usage_rule": item_usage_rule,
        "routing_rule": routing_rule,
        "price_rule": price_rule,
        "weight_fields_rule": weight_fields_rule,
        "leaves_behind_rule": leaves_behind_rule,
        "bundle_rule": bundle_rule,
        "adventure_rule": adventure_rule,
        "goal_rule": goal_rule,
        "parcel_rule": parcel_rule,
        "starting_tables_rule": starting_tables_rule,
        "starting_equipment_tables": starting_equipment_tables,
        "enchantments": enchantments,
    }


TOPICS: dict[str, tuple[str, str | None, tuple[str, ...], tuple[str, ...]]] = {
    "characters": (
        "Who you are, the club's characters, play copies and awards.",
        None,
        (
            "whoami",
            "list_characters",
            "get_character",
            "preview_character",
            "get_play_copy",
            "propose_awards",
        ),
        (),
    ),
    "items": (
        "Search, read and propose items and item tags.",
        None,
        (
            "search_items",
            "get_item",
            "get_item_usage",
            "list_item_tags",
            "list_proposed_items",
            "propose_item",
            "propose_item_update",
            "propose_item_retire",
            "propose_tag",
            "propose_tag_retire",
            "propose_tag_delete",
        ),
        (
            "coin_range_rule",
            "price_rule",
            "weight_fields_rule",
            "leaves_behind_rule",
            "item_usage_rule",
        ),
    ),
    "shops": (
        "Shops, their stock and buy lists, and rotations.",
        "shops",
        (
            "list_shops",
            "get_shop",
            "list_rotations",
            "propose_shop",
            "propose_shop_stock",
            "propose_rotation",
            "propose_rotation_update",
            "propose_rotation_retire",
        ),
        ("rotation_rule", "shop_dates_rule", "shop_departments_rule", "shop_buy_list_rule"),
    ),
    "bundles": (
        "Propose many linked changes in one bundle.",
        None,
        ("propose_bundle",),
        ("bundle_rule",),
    ),
    "starting_equipment": (
        "Starting equipment tables, lines and level grants.",
        None,
        (
            "list_starting_equipment",
            "propose_starting_class_entry",
            "propose_starting_class_entry_remove",
            "propose_starting_background_entry",
            "propose_starting_background_entry_remove",
            "propose_starting_level_grant",
            "propose_starting_level_remove",
            "propose_starting_magic_entitlement",
        ),
        ("starting_equipment_rule", "starting_tables_rule", "starting_equipment_tables"),
    ),
    "character_options": (
        "Species, classes and backgrounds.",
        None,
        (
            "list_character_options",
            "list_effect_gaps",
            "propose_character_option",
            "propose_character_option_update",
        ),
        ("character_options_rule",),
    ),
    "character_build": (
        "Subclasses, feats and option features.",
        None,
        (
            "list_subclasses",
            "list_feats",
            "list_option_features",
            "propose_subclass",
            "propose_subclass_update",
            "propose_feat",
            "propose_feat_update",
            "propose_option_feature",
            "propose_option_feature_update",
        ),
        ("character_build_rule", "effects_rule"),
    ),
    "spells": (
        "Spells and their proposals.",
        None,
        ("list_spells", "get_spell", "propose_spell", "propose_spell_update"),
        ("spells_rule",),
    ),
    "enchantments": (
        "Enchantments and enchanted items.",
        None,
        (
            "list_enchantments",
            "propose_enchantment",
            "propose_enchantment_update",
            "propose_enchantment_retire",
            "propose_enchanted_item",
        ),
        ("enchantments",),
    ),
    "downtime": (
        "Downtime actions and their adventures.",
        "downtime",
        (
            "list_downtime_actions",
            "get_downtime_action",
            "propose_downtime_action",
            "propose_downtime_action_update",
            "propose_downtime_action_retire",
        ),
        ("cost_rule", "adventure_rule", "weight_rule"),
    ),
    "quests": (
        "Quests and their rewards.",
        "quests",
        (
            "list_quests",
            "get_quest",
            "propose_quest",
            "propose_quest_update",
            "propose_quest_retire",
        ),
        ("weight_rule",),
    ),
    "goals": (
        "Club goals, their needs and rewards.",
        "goals",
        ("list_goals", "get_goal", "propose_goal", "propose_goal_update"),
        ("goal_rule",),
    ),
    "parcels": (
        "Loot parcels: list them and propose new ones, changes and placements.",
        None,
        ("list_parcels", "propose_parcel", "propose_parcel_update", "propose_parcel_placement"),
        ("parcel_rule",),
    ),
    "sessions": (
        "Play sessions: dates, notes, recap, who played, and propose a table's update.",
        "sessions",
        (
            "list_sessions",
            "get_session",
            "propose_session_update",
            "withdraw_session_update",
        ),
        (),
    ),
    "map": (
        "Maps, terrain, locations, encounters and visits. No tool makes, edits or deletes a whole "
        "map. Club admins make maps on the site.",
        "map",
        (
            "list_maps",
            "get_map_terrain",
            "list_map_locations",
            "propose_map_terrain",
            "propose_location",
            "propose_location_update",
            "propose_encounter",
            "propose_visits",
        ),
        (),
    ),
    "proposals": (
        "Validate, edit and read your proposals and batches.",
        None,
        (
            "validate",
            "update_pending_proposal",
            "list_proposed_changes",
            "get_batch",
            "list_batches",
        ),
        (),
    ),
    "site": (
        "This server, the changelog, and feedback to site admins.",
        None,
        (
            "describe_mcp",
            "list_changelog",
            "report_to_site_admins",
            "propose_feature_request",
            "search_site_features",
        ),
        ("routing_rule", "changelog_rule"),
    ),
}

INDEX_KEYS = (
    "app_version",
    "changelog_rule",
    "kinds",
    "limits",
    "allowed_values",
    "features",
    "features_off_rule",
    "units",
    "coin_rule",
    "paging_rule",
)

INDEX_HOW_TO = (
    "Call describe_mcp with topic=<name> for one topic's tools and rules. "
    "Call it with tool=<name> for one tool's full description and fields."
)


def _topic_off(ctx, topic: str) -> str | None:
    """Return the feature-off message for a topic, or None when it is available."""
    feature = TOPICS[topic][1]
    return feature_off_message(ctx.club, feature) if feature else None


def _tool_off(ctx, name: str) -> str | None:
    return tool_refusal(ctx, name)


def _valid_topics(ctx) -> list[str]:
    return [t for t in TOPICS if _topic_off(ctx, t) is None]


def _valid_tools(ctx) -> list[str]:
    return [n for t in _valid_topics(ctx) for n in TOPICS[t][2] if _tool_off(ctx, n) is None]


def _topic_of(tool: str) -> str | None:
    return next((t for t, spec in TOPICS.items() if tool in spec[2]), None)


def _summary(description: str) -> str:
    """Return the first paragraph of a tool description on one line."""
    first = description.strip().split("\n\n", 1)[0]
    return " ".join(first.split())


def describe_index(ctx) -> dict[str, Any]:
    """Return the short index: shared keys plus the topics this club can use."""
    full = describe_all(ctx)
    out = {key: full[key] for key in INDEX_KEYS}
    out["topics"] = [
        {
            "name": name,
            "summary": spec[0],
            "tools": [n for n in spec[2] if _tool_off(ctx, n) is None],
        }
        for name, spec in TOPICS.items()
        if _topic_off(ctx, name) is None
    ]
    if getattr(ctx, "guest_table_ids", None) is not None:
        out["topics"] = [t for t in out["topics"] if t["tools"]]
    out["how_to"] = INDEX_HOW_TO
    return out


def _normalise(name: str) -> str:
    return name.strip().lower().replace(" ", "_").replace("-", "_")


def _describe_topic(ctx, topic: str) -> dict[str, Any]:
    key = _normalise(topic)
    if key not in TOPICS:
        raise ToolError(f"Unknown topic '{topic}'. Valid topics: {', '.join(_valid_topics(ctx))}.")
    off = _topic_off(ctx, key)
    if off is not None:
        raise ToolError(f"{off} Valid topics: {', '.join(_valid_topics(ctx))}.")
    summary, _feature, tool_names, keys = TOPICS[key]
    full = describe_all(ctx)
    by_name = {t["name"]: t for t in full["tools"]}
    tools = []
    for name in tool_names:
        entry = by_name.get(name)
        if entry is None:
            continue
        tools.append({**entry, "description": _summary(entry["description"])})
    out: dict[str, Any] = {"topic": key, "summary": summary, "tools": tools}
    for k in keys:
        out[k] = full[k]
    return out


def _describe_tool(ctx, tool: str) -> dict[str, Any]:
    name = tool.strip()
    topic = _topic_of(name)
    if topic is None:
        raise ToolError(f"Unknown tool '{tool}'. Valid tools: {', '.join(_valid_tools(ctx))}.")
    off = _tool_off(ctx, name) or _topic_off(ctx, topic)
    if off is not None:
        raise ToolError(f"{off} Valid tools: {', '.join(_valid_tools(ctx))}.")
    entry = next(t for t in describe_all(ctx)["tools"] if t["name"] == name)
    return {"topic": topic, "tool": entry}


@agent_tool(read_only=True, structured=False)
def describe_mcp(ctx, topic: str | None = None, tool: str | None = None) -> dict[str, Any]:
    """Call with no arguments for a short index; then ask for one topic or one tool.

    The call without arguments returns only the index: the topics with one line each,
    the kinds, limits, allowed values, features, app version and how_to. It does not
    return every tool. Ask for a topic or a tool to read the rest. The result is one
    compact JSON text block.

    Arguments (give at most one):
    - topic: one topic name, such as items, shops or starting_equipment. Returns that
      topic's tool summaries and rules. Spaces and hyphens work in place of underscores.
    - tool: one tool name. Returns its full entry (description and fields).
    - neither: the short index.

    A topic or tool returns:
    - tools: list of {name, description, fields[], accepts_idempotency_key, read_only}
      Each field has: name, type (real type, "|"-joined for unions, "any" when the
      schema sets no type), types (list of non-null types), nullable, and for
      arrays items_type; plus required, default, enum, limit {key, value}
    - kinds: list of {key, label} from the change kind registry
    - limits: all integer values from LIMITS (e.g., max_name, min_cost)
    - allowed_values: all non-integer values from LIMITS (e.g., statuses, magic_types,
      shop_colors, shop_silhouettes, buildings, shop_buildings, coin_units)
    - cost_rule: human-readable rule for downtime action cost
    - coin_rule: human-readable rule for the coin unit (copper pieces)
    - rotation_rule: human-readable rule for rotation fields (start_date/end_date map
      to open_date/close_date; no end date means never closes; at least one shop;
      update replaces the shop list; retire sets the end date and never deletes;
      stale refusal at approval; past dates allowed)
    - bundle_rule: human-readable rule for bundles (child kinds, order, name reuse,
      dependency refusal, 25-child limit)
    - adventure_rule: the optional nested adventure on propose_downtime_action and
      propose_downtime_action_update (keys, gates, targets, limits, secret entries,
      bundle item_ref)
    - goal_rule: club goals: status values, percent, needs, opened and planned rewards
    - parcel_rule: loot parcels: GM and club admin only, kinds, one-time, placement, approval
    - app_version: the running app version, or null
    - changelog_rule: how to read what is new with list_changelog
    - character_options_rule: species, classes and backgrounds: the 60-character unique
      name, sort order, hit die of a class, deactivate and reactivate, no delete,
      club admin only, undo
    - character_build_rule: subclasses, feats and features: limits, choice kinds, club admin only
    - effects_rule: the effects of feats, features and options: shape, limits, examples
    - spells_rule: spells: read tools, limits, choice keys, classes, scaling, club admin only
    - paging_rule: how to page through the read lists that support it
    - routing_rule: when to use report_to_site_admins vs propose_feature_request
    - price_rule: value_cp is the price of value_units units, with an example
    - weight_fields_rule: what each weight field returned by the item read tools means
    - enchantments: the four enchantment kinds with their tools and fields, the read
      tools, bundle keys and order, the enchantment temp id family, limits, the copper
      unit sentence, and rules for enchantments, enchanted items, shops, tags and
      player enchanting (which stays on the site)
    - starting_equipment_tables: the eight starting equipment kinds, their tools,
      the read tool name, max_starting_lines, level ranges, magic bands, and the
      coin unit sentence
    """
    if topic is not None and tool is not None:
        raise ToolError("Give topic or tool, not both.")
    if topic is not None:
        return _describe_topic(ctx, topic)
    if tool is not None:
        return _describe_tool(ctx, tool)
    return describe_index(ctx)
