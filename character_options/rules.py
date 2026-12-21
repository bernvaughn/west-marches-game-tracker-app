"""Fixed rules and validation for character features.

This module must not import models at module level: ``models.py`` imports it.
"""

import re

from character_options.editions import BOTH, clash_q
from core import dice
from items import weapons
from player_characters.models import ABILITIES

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
DAMAGE_TYPE_KEYS = frozenset(key for key, _label in DAMAGE_TYPES)

# (key, label, ability key), in the standard order.
SKILLS = [
    ("acrobatics", "Acrobatics", "dexterity"),
    ("animal_handling", "Animal Handling", "wisdom"),
    ("arcana", "Arcana", "intelligence"),
    ("athletics", "Athletics", "strength"),
    ("deception", "Deception", "charisma"),
    ("history", "History", "intelligence"),
    ("insight", "Insight", "wisdom"),
    ("intimidation", "Intimidation", "charisma"),
    ("investigation", "Investigation", "intelligence"),
    ("medicine", "Medicine", "wisdom"),
    ("nature", "Nature", "intelligence"),
    ("perception", "Perception", "wisdom"),
    ("performance", "Performance", "charisma"),
    ("persuasion", "Persuasion", "charisma"),
    ("religion", "Religion", "intelligence"),
    ("sleight_of_hand", "Sleight of Hand", "dexterity"),
    ("stealth", "Stealth", "dexterity"),
    ("survival", "Survival", "wisdom"),
]
SAVES = [(key, label) for key, _short, label in ABILITIES]
SKILL_KEYS = frozenset(key for key, _label, _ability in SKILLS)
SAVE_KEYS = frozenset(key for key, _label in SAVES)
_SKILL_LABELS = {key: label for key, label, _ability in SKILLS}

TOOLS = [
    ("alchemists_supplies", "Alchemist's Supplies"),
    ("brewers_supplies", "Brewer's Supplies"),
    ("calligraphers_supplies", "Calligrapher's Supplies"),
    ("carpenters_tools", "Carpenter's Tools"),
    ("cartographers_tools", "Cartographer's Tools"),
    ("cobblers_tools", "Cobbler's Tools"),
    ("cooks_utensils", "Cook's Utensils"),
    ("glassblowers_tools", "Glassblower's Tools"),
    ("jewelers_tools", "Jeweler's Tools"),
    ("leatherworkers_tools", "Leatherworker's Tools"),
    ("masons_tools", "Mason's Tools"),
    ("painters_supplies", "Painter's Supplies"),
    ("potters_tools", "Potter's Tools"),
    ("smiths_tools", "Smith's Tools"),
    ("tinkers_tools", "Tinker's Tools"),
    ("weavers_tools", "Weaver's Tools"),
    ("woodcarvers_tools", "Woodcarver's Tools"),
    ("disguise_kit", "Disguise Kit"),
    ("forgery_kit", "Forgery Kit"),
    ("herbalism_kit", "Herbalism Kit"),
    ("navigators_tools", "Navigator's Tools"),
    ("poisoners_kit", "Poisoner's Kit"),
    ("thieves_tools", "Thieves' Tools"),
    ("dice_set", "Dice (Gaming Set)"),
    ("dragonchess_set", "Dragonchess (Gaming Set)"),
    ("playing_card_set", "Playing Cards (Gaming Set)"),
    ("three_dragon_ante_set", "Three-Dragon Ante (Gaming Set)"),
    ("bagpipes", "Bagpipes (Musical Instrument)"),
    ("drum", "Drum (Musical Instrument)"),
    ("dulcimer", "Dulcimer (Musical Instrument)"),
    ("flute", "Flute (Musical Instrument)"),
    ("horn", "Horn (Musical Instrument)"),
    ("lute", "Lute (Musical Instrument)"),
    ("lyre", "Lyre (Musical Instrument)"),
    ("pan_flute", "Pan Flute (Musical Instrument)"),
    ("shawm", "Shawm (Musical Instrument)"),
    ("viol", "Viol (Musical Instrument)"),
    ("vehicles_land", "Vehicles (Land)"),
    ("vehicles_water", "Vehicles (Water)"),
]
TOOL_KEYS = frozenset(key for key, _label in TOOLS)
_TOOL_LABELS = dict(TOOLS)


def tool_label(key):
    """Return the display name for a tool key, or the key when unknown."""
    return _TOOL_LABELS.get(key, key)


CHOICE_KINDS = [
    ("", "No choice"),
    ("skill", "Skill"),
    ("expertise", "Expertise"),
    ("tool", "Tool"),
    ("skill_tool", "Skill or tool"),
    ("feat", "Feat"),
    ("option", "Option"),
    ("subclass", "Subclass"),
    ("mastery", "Weapon mastery"),
]
CHOICE_KIND_KEYS = frozenset(key for key, _label in CHOICE_KINDS if key)
# Kinds whose pick is a skill or tool key stored in CharacterChoice.skill.
KEY_CHOICE_KINDS = frozenset({"skill", "expertise", "tool", "skill_tool"})

CHOICE_TIMINGS = [
    ("build", "When the character is built"),
    ("use", "At each use"),
    ("long_rest", "After each long rest"),
]
CHOICE_TIMING_KEYS = frozenset(key for key, _label in CHOICE_TIMINGS)
TIMED_CHOICE_KINDS = frozenset({"option", "skill", "expertise", "tool", "skill_tool"})
STATE_NAME_MAX = 30

FEAT_CATEGORIES = [
    ("origin", "Origin"),
    ("general", "General"),
    ("fighting_style", "Fighting Style"),
    ("epic_boon", "Epic Boon"),
    ("other", "Other"),
]
FEAT_CATEGORY_KEYS = frozenset(key for key, _label in FEAT_CATEGORIES)

CLASS_ROLES = [
    ("any", "Any class level"),
    ("first", "First class only"),
    ("added", "Added class only"),
]
CLASS_ROLE_KEYS = frozenset(key for key, _label in CLASS_ROLES)

USES_KINDS = [
    ("", "No uses"),
    ("fixed", "Fixed number"),
    ("proficiency", "Proficiency bonus"),
    ("ability", "Ability modifier"),
    ("table", "Level table (first column)"),
]
USES_KIND_KEYS = frozenset(key for key, _label in USES_KINDS if key)
RECHARGES = [
    ("", "No recharge"),
    ("short", "Short rest"),
    ("long", "Long rest"),
    ("long_dice", "After a number of long rests"),
    ("short_or_long", "Short or long rest"),
    ("short_one", "One on a short rest, all on a long rest"),
    ("dawn", "Dawn"),
]
RECHARGE_KEYS = frozenset(key for key, _label in RECHARGES if key)
RECHARGE_DICE_MAX = 12
RESTORE_KINDS = [
    ("", "No restore cost"),
    ("spell_slot", "Spell slot"),
    ("pact_slot", "Pact Magic slot"),
    ("resource", "Class pool points or dice"),
]
ABILITY_KEYS = frozenset(key for key, _short, _label in ABILITIES)
USES_MAX = 20
TABLE_USES_MAX = 30
UNLIMITED = "unlimited"
RESOURCES = [
    ("", "No pool"),
    ("channel_divinity", "Channel Divinity"),
    ("bardic_inspiration", "Bardic Inspiration"),
    ("rage", "Rage"),
    ("wild_shape", "Wild Shape"),
    ("focus_points", "Focus Points"),
    ("sorcery_points", "Sorcery Points"),
    ("psionic_energy_dice", "Psionic Energy Dice"),
    ("healing_light", "Healing Light"),
]
RESOURCE_KEYS = frozenset(key for key, _label in RESOURCES if key)
_RESOURCE_LABELS = {key: label for key, label in RESOURCES if key}


def resource_label(key):
    """Return the label for a pool key, or "" when blank or unknown."""
    return _RESOURCE_LABELS.get(key or "", "")


def table_uses(text):
    """Return a level table value as uses: an int 0 to 30, ``UNLIMITED``, or None."""
    text = text.strip() if isinstance(text, str) else ""
    if re.fullmatch(r"[0-9]{1,2}", text):
        number = int(text)
        return number if number <= TABLE_USES_MAX else None
    if text.lower() == UNLIMITED:
        return UNLIMITED
    return None


TABLE_COLUMNS_MAX = 12
TABLE_ROWS_MAX = 20
TABLE_COLUMN_NAME_MAX = 30
TABLE_VALUE_MAX = 20
FORMULAS_MAX = 4
FORMULA_PER_LEVEL_MAX = 10
FORMULA_DIVISOR_MAX = 10
FORMULA_KEYS = frozenset({"name", "per_level", "divisor", "ability"})

FEATURE_NAME_MAX = 80
OPTION_NAME_MAX = 80
DESCRIPTION_MAX = 4000
OPTION_DESCRIPTION_MAX = 1000
NOTE_MAX = 200
PREREQUISITE_MAX = 200
CHOICE_COUNT_MAX = 10
CHOICE_COUNT_KINDS = [("fixed", "Fixed number"), ("table", "Level table (first column)")]
CHOICE_COUNT_KIND_KEYS = frozenset(key for key, _ in CHOICE_COUNT_KINDS)
LEVEL_MIN = 1
LEVEL_MAX = 20
SRD_SUMMARY_MAX = 400


def choice_key_label(key):
    """Return the label of a skill or tool key, or the key when unknown."""
    return _SKILL_LABELS.get(key) or _TOOL_LABELS.get(key, key)


def skill_label(key):
    """Return the label for a skill key, or the key itself when unknown."""
    return _SKILL_LABELS.get(key, key)


def _key_list_errors(value, valid, label):
    if not isinstance(value, (list, tuple)):
        return f"{label} must be a list."
    bad = [v for v in value if v not in valid]
    if bad:
        return f"Unknown {label}: {', '.join(str(b) for b in bad)}."
    if len(set(value)) != len(value):
        return f"{label} has duplicates."
    return None


def feature_field_errors(fields):
    """Check a feature's fields without touching the database.

    Args:
        fields: dict with any of name, level, description, grants_skills,
            grants_saves, grants_tools, choice_kind, choice_count, choice_from, class_role,
            uses_kind, uses_count, uses_ability, recharge, restore_with, resource, level_table,
            formulas and effects.
            ``formulas`` is checked only when the key is present.

    Returns:
        dict: field name to message. Empty when valid.
    """
    errors = {}
    name = (fields.get("name") or "").strip()
    if not name:
        errors["name"] = "Name is required."
    elif len(name) > FEATURE_NAME_MAX:
        errors["name"] = f"Name must be {FEATURE_NAME_MAX} characters or fewer."

    level = fields.get("level")
    if isinstance(level, bool) or not isinstance(level, int):
        errors["level"] = "Level must be a whole number."
    elif not LEVEL_MIN <= level <= LEVEL_MAX:
        errors["level"] = f"Level must be {LEVEL_MIN} to {LEVEL_MAX}."

    if len(fields.get("description") or "") > DESCRIPTION_MAX:
        errors["description"] = f"Description must be {DESCRIPTION_MAX} characters or fewer."

    for field, valid, label in (
        ("grants_skills", SKILL_KEYS, "skill keys"),
        ("grants_saves", SAVE_KEYS, "save keys"),
        ("grants_tools", TOOL_KEYS, "tool keys"),
    ):
        msg = _key_list_errors(fields.get(field) or [], valid, label)
        if msg:
            errors[field] = msg

    if (fields.get("class_role") or "any") not in CLASS_ROLE_KEYS:
        errors["class_role"] = "Unknown class role."

    errors.update(_uses_errors(fields))
    if message := _restore_errors(fields):
        errors["restore_with"] = message
    resource = fields.get("resource") or ""
    if resource and resource not in RESOURCE_KEYS:
        errors["resource"] = "Unknown pool."
    elif resource and not fields.get("uses_kind"):
        errors["resource"] = "A pool needs uses."
    if (fields.get("recharge") or "") and fields["recharge"] not in RECHARGE_KEYS:
        errors["recharge"] = "Unknown recharge."
    if "recharge_dice" in fields:
        msg = _recharge_dice_errors(fields.get("recharge") or "", fields["recharge_dice"])
        if msg:
            errors["recharge_dice"] = msg
    msg = _level_table_errors(fields.get("level_table"))
    if msg:
        errors["level_table"] = msg
    if "formulas" in fields:
        msg = _formulas_errors(fields["formulas"], fields.get("level_table"))
        if msg:
            errors["formulas"] = msg
    _choice_errors(fields, errors)
    _state_errors(fields, errors)
    _effects_errors(fields, errors)
    return errors


def normalize_recharge_dice(text):
    """Return the short dice form when the text parses, else the stripped text."""
    text = (text or "").strip()
    try:
        return dice.short(text)
    except dice.FormulaError:
        return text


def _recharge_dice_errors(recharge, text):
    """Return the first problem with a feature's recharge dice, or None when valid."""
    text = (text or "").strip()
    if recharge != "long_dice":
        return "Dice are only for recharge after a number of long rests." if text else None
    if not text:
        return "Type the dice, such as 1d4."
    if len(text) > RECHARGE_DICE_MAX:
        return f"Use at most {RECHARGE_DICE_MAX} characters."
    try:
        dice.parse(text)
    except dice.FormulaError as exc:
        return str(exc)
    return None


def _state_errors(fields, errors):
    """Add the messages for a feature's state name and choice timing."""
    state_name = fields.get("state_name") or ""
    if not isinstance(state_name, str) or len(state_name.strip()) > STATE_NAME_MAX:
        errors["state_name"] = f"State name must be {STATE_NAME_MAX} characters or fewer."
    timing = fields.get("choice_timing") or "build"
    if timing not in CHOICE_TIMING_KEYS:
        errors["choice_timing"] = "Unknown choice timing."
    elif timing != "build":
        if (fields.get("choice_kind") or "") not in TIMED_CHOICE_KINDS:
            errors["choice_timing"] = (
                "A timed choice needs the choice kind option, skill, expertise or tool."
            )
        elif fields.get("choice_count") != 1:
            errors["choice_timing"] = "A timed choice picks exactly 1."


def _effects_errors(fields, errors):
    """Add the messages for a feature's ``effects`` key, when the dict has one."""
    if "effects" not in fields:
        return
    from character_options import effects

    messages = effects.effect_errors(
        effects.normalize(fields["effects"]),
        source_kind="feature",
        choice_kind=fields.get("choice_kind") or "",
        state_name=(fields.get("state_name") or "").strip(),
    )
    if messages:
        errors["effects"] = " ".join(messages)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _uses_errors(fields):
    errors = {}
    kind = fields.get("uses_kind") or ""
    count = fields.get("uses_count") or 0
    ability = fields.get("uses_ability") or ""
    if kind and kind not in USES_KIND_KEYS:
        errors["uses_kind"] = "Unknown uses kind."
        return errors
    if not _is_int(count):
        errors["uses_count"] = "Uses count must be a whole number."
        return errors
    if kind == "fixed":
        if not 1 <= count <= USES_MAX:
            errors["uses_count"] = f"Fixed uses must be 1 to {USES_MAX}."
    elif count:
        errors["uses_count"] = "Uses count must be 0 unless the uses are a fixed number."
    if kind == "ability":
        if ability not in ABILITY_KEYS:
            errors["uses_ability"] = "Choose an ability for the uses."
    elif ability:
        errors["uses_ability"] = "Uses ability must be blank unless the uses use an ability."
    if kind == "table":
        table = fields.get("level_table")
        if not table:
            errors["uses_kind"] = "Level table uses need a level table."
        elif _level_table_errors(table) is None and any(
            table_uses(row["values"][0]) is None for row in table["rows"]
        ):
            errors["uses_kind"] = (
                "For level table uses, the first column must be 0 to 30 or Unlimited on every row."
            )
    return errors


def _restore_errors(fields):
    cost = fields.get("restore_with", {})
    if not isinstance(cost, dict):
        return "Restore cost must be an object."
    if not cost:
        return None
    kind = cost.get("kind")
    if kind == "spell_slot":
        level = cost.get("min_level")
        if set(cost) != {"kind", "min_level"} or not _is_int(level) or not 1 <= level <= 9:
            return "A spell slot cost needs only a minimum slot level from 1 to 9."
    elif kind == "pact_slot":
        if set(cost) != {"kind"}:
            return "A Pact Magic slot cost needs only the kind."
    elif kind == "resource":
        pool = cost.get("resource")
        amount = cost.get("amount")
        if (
            set(cost) != {"kind", "resource", "amount"}
            or not isinstance(pool, str)
            or pool not in RESOURCE_KEYS
            or not _is_int(amount)
            or not 1 <= amount <= TABLE_USES_MAX
        ):
            return f"A class pool cost needs a pool and an amount from 1 to {TABLE_USES_MAX}."
        if pool == fields.get("resource"):
            return "A pool cannot pay for its own uses."
    else:
        return "Unknown restore cost kind."
    if not fields.get("uses_kind"):
        return "A restore cost needs uses."
    return None


def _level_table_errors(table):
    """Return the first problem with a level table, or None when it is valid."""
    if table is None or table == {}:
        return None
    if not isinstance(table, dict) or set(table) != {"columns", "rows"}:
        return "A level table has only columns and rows."
    columns, rows = table["columns"], table["rows"]
    if not isinstance(columns, list) or not 1 <= len(columns) <= TABLE_COLUMNS_MAX:
        return f"A level table has 1 to {TABLE_COLUMNS_MAX} columns."
    seen = set()
    for name in columns:
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= TABLE_COLUMN_NAME_MAX:
            return f"A column name is 1 to {TABLE_COLUMN_NAME_MAX} characters."
        if name.strip().lower() in seen:
            return "Column names must be different."
        seen.add(name.strip().lower())
    if not isinstance(rows, list) or not 1 <= len(rows) <= TABLE_ROWS_MAX:
        return f"A level table has 1 to {TABLE_ROWS_MAX} rows."
    previous = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"level", "values"}:
            return "A row has only a level and values."
        level = row["level"]
        if not _is_int(level) or not LEVEL_MIN <= level <= LEVEL_MAX:
            return f"A row level is {LEVEL_MIN} to {LEVEL_MAX}."
        if level <= previous:
            return "Row levels must rise."
        previous = level
        values = row["values"]
        if not isinstance(values, list) or len(values) != len(columns):
            return "A row needs one value per column."
        for value in values:
            if not isinstance(value, str) or len(value) > TABLE_VALUE_MAX:
                return f"A value is text of {TABLE_VALUE_MAX} characters or fewer."
    return None


def normalize_formulas(value):
    """Return formulas with defaults filled and names stripped.

    A value that is not a list of dicts, or a dict with a non-text name, is
    returned unchanged so ``feature_field_errors`` can refuse it.
    """
    if not isinstance(value, list):
        return value
    result = []
    for item in value:
        if not isinstance(item, dict):
            result.append(item)
            continue
        item = dict(item)
        if isinstance(item.get("name"), str):
            item["name"] = item["name"].strip()
        item.setdefault("divisor", 1)
        item.setdefault("ability", "")
        result.append(item)
    return result


def _formula_error(formula, seen, columns):
    """Return the first problem with one formula, or None."""
    if not isinstance(formula, dict):
        return "A formula is an object."
    if set(formula) - FORMULA_KEYS:
        return "A formula has only name, per_level, divisor and ability."
    name = formula.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= TABLE_COLUMN_NAME_MAX:
        return f"A formula name is 1 to {TABLE_COLUMN_NAME_MAX} characters."
    key = name.strip().lower()
    if key in seen:
        return "Formula names must be different."
    seen.add(key)
    if key in columns:
        return "A formula name must differ from the level table columns."
    per_level = formula.get("per_level")
    if not _is_int(per_level) or not 0 <= per_level <= FORMULA_PER_LEVEL_MAX:
        return f"A formula per_level is 0 to {FORMULA_PER_LEVEL_MAX}."
    divisor = formula.get("divisor", 1)
    if not _is_int(divisor) or not 1 <= divisor <= FORMULA_DIVISOR_MAX:
        return f"A formula divisor is 1 to {FORMULA_DIVISOR_MAX}."
    ability = formula.get("ability", "")
    if not isinstance(ability, str) or (ability and ability not in ABILITY_KEYS):
        return "A formula ability is blank or an ability key."
    if per_level == 0 and not ability:
        return "A formula needs per_level above 0 or an ability."
    return None


def _formulas_errors(formulas, level_table):
    """Return the first problem with a feature's formulas, or None when valid."""
    if formulas is None or formulas == []:
        return None
    if not isinstance(formulas, list):
        return "Formulas are a list."
    if len(formulas) > FORMULAS_MAX:
        return f"A feature has at most {FORMULAS_MAX} formulas."
    columns = set()
    if isinstance(level_table, dict) and isinstance(level_table.get("columns"), list):
        columns = {c.strip().lower() for c in level_table["columns"] if isinstance(c, str)}
    seen = set()
    for formula in formulas:
        msg = _formula_error(formula, seen, columns)
        if msg:
            return msg
    return None


def _table_count_errors(fields, kind, count, errors):
    if count:
        errors["choice_count"] = "Choice count must be 0 when the count follows the level table."
    if kind == "subclass":
        errors["choice_count_kind"] = "A subclass choice has a fixed count."
        return
    table = fields.get("level_table")
    rows = table.get("rows") if isinstance(table, dict) else None
    if not isinstance(rows, list) or not rows:
        errors["level_table"] = "A table count needs at least one level table row."
        return
    for row in rows:
        values = row.get("values") if isinstance(row, dict) else None
        first = table_uses(values[0]) if isinstance(values, list) and values else None
        if isinstance(first, bool) or not isinstance(first, int) or first > CHOICE_COUNT_MAX:
            errors["level_table"] = (
                f"Each first column value must be a whole number from 0 to {CHOICE_COUNT_MAX}."
            )
            return


def _choice_errors(fields, errors):
    kind = fields.get("choice_kind") or ""
    count = fields.get("choice_count") or 0
    choice_from = fields.get("choice_from") or []
    count_kind = fields.get("choice_count_kind") or "fixed"
    if count_kind not in CHOICE_COUNT_KIND_KEYS:
        errors["choice_count_kind"] = "Unknown choice count kind."
        return
    if kind and kind not in CHOICE_KIND_KEYS:
        errors["choice_kind"] = "Unknown choice kind."
        return
    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= CHOICE_COUNT_MAX:
        errors["choice_count"] = f"Choice count must be 0 to {CHOICE_COUNT_MAX}."
        return
    if not kind:
        if count_kind == "table":
            errors["choice_count_kind"] = "A table count needs a choice kind."
        if count:
            errors["choice_count"] = "Choice count must be 0 when there is no choice."
        if choice_from:
            errors["choice_from"] = "Choose from must be empty when there is no choice."
        return
    if count_kind == "table":
        _table_count_errors(fields, kind, count, errors)
    elif count < 1:
        errors["choice_count"] = "A choice needs a count of 1 or more."
    elif kind == "subclass" and count != 1:
        errors["choice_count"] = "A subclass choice has a count of 1."
    if kind in ("skill", "expertise"):
        msg = _key_list_errors(choice_from, SKILL_KEYS, "skill keys")
    elif kind == "tool":
        msg = _key_list_errors(choice_from, TOOL_KEYS, "tool keys")
    elif kind == "skill_tool":
        msg = _key_list_errors(choice_from, SKILL_KEYS | TOOL_KEYS, "skill or tool keys")
    elif kind == "feat":
        msg = _key_list_errors(choice_from, FEAT_CATEGORY_KEYS, "feat categories")
    elif kind == "mastery":
        msg = _key_list_errors(choice_from, weapons.WEAPON_CATEGORY_KEYS, "weapon categories")
    else:
        msg = "Choose from must be empty for this kind." if choice_from else None
    if msg:
        errors["choice_from"] = msg


def validate_feature(club, source, fields, *, instance=None):
    """Validate a feature for a source. Returns every error at once.

    Args:
        club: The accounts.Club the feature belongs to.
        source: A Species, CharacterClass, Subclass or Background of ``club``.
        fields: dict of feature fields (see ``feature_field_errors``). An
            ``edition`` key sets the edition checked; it defaults to the
            instance's edition, then "both".
        instance: The OptionFeature being edited, excluded from checks.

    Returns:
        dict: field name to message. Empty when valid.
    """
    from character_options.models import (
        Background,
        CharacterClass,
        OptionFeature,
        Species,
        Subclass,
    )

    errors = feature_field_errors(fields)
    source_fields = {
        Species: "species",
        CharacterClass: "character_class",
        Subclass: "subclass",
        Background: "background",
    }
    source_field = source_fields.get(type(source))
    if source_field is None:
        errors["source"] = "Choose a species, class, subclass or background."
        return errors
    if source.club_id != club.pk:
        errors["source"] = "That source belongs to another club."
        return errors

    role = fields.get("class_role") or "any"
    if role != "any" and role in CLASS_ROLE_KEYS and source_field != "character_class":
        errors["class_role"] = "A class role is only on a class feature."

    existing = OptionFeature.objects.for_club(club).filter(**{source_field: source})
    if instance is not None and instance.pk:
        existing = existing.exclude(pk=instance.pk)
    edition = fields.get("edition", instance.edition if instance is not None else BOTH)
    existing = existing.filter(clash_q(edition))
    name = (fields.get("name") or "").strip()
    if name and "name" not in errors and existing.filter(name__iexact=name).exists():
        errors["name"] = "This source already has a feature with that name."

    if fields.get("choice_kind") == "subclass":
        if source_field != "character_class":
            errors["choice_kind"] = "A subclass choice is only on a class feature."
        elif (
            fields.get("is_active", True)
            and existing.filter(choice_kind="subclass", is_active=True).exists()
        ):
            errors["choice_kind"] = "This class already has an active subclass choice."
    if (
        "state_name" not in errors
        and "state_name" in fields
        and not (fields["state_name"] or "").strip()
        and instance is not None
        and instance.pk
        and _has_while_on_option(instance)
    ):
        errors["state_name"] = "An option has a while-on effect, so the feature needs a state name."
    return errors


def _has_while_on_option(feature):
    """Return True when an active option of ``feature`` has a while_on effect."""
    return any(
        isinstance(effect, dict) and effect.get("condition") == "while_on"
        for option in feature.options.filter(is_active=True)
        for effect in option.effects or []
    )
