"""Effects: what a feat, feature or option does to a sheet number.

An effect is a small dict stored in a JSON list. This module owns the vocabulary
(targets, amounts, conditions), the limits, the checks and the plain-words text.
It reads no database. ``rules`` imports this module inside a function, because this
module imports ``rules`` at the top.

Later epics add targets with ``register_target``; the shape does not change.
"""

import re
from dataclasses import dataclass

from character_options import movement, rules
from core.formatting import MINUS, format_modifier
from items import weapons

EFFECTS_MAX = 8
VALUE_MIN = -20
VALUE_MAX = 20
CHOOSE_COUNT_MAX = 6
CAP_MIN = 1
CAP_MAX = 30
ID_MAX = 8
ADJUSTMENT_MAX = 99
CHOICE = "choice"
ALL_SKILLS = "all"

AMOUNTS = [
    ("fixed", "Fixed number"),
    ("per_level", "Per character level"),
    ("per_class_level", "Per level in the class"),
    ("proficiency", "Proficiency bonus"),
    ("ability_mod", "Ability modifier"),
    ("proficient", "Proficiency"),
    ("expertise", "Expertise"),
    ("half_proficiency", "Half the Proficiency Bonus on skills you lack"),
    ("proficient_or_expertise", "Proficiency, or Expertise if already proficient"),
    ("advantage", "Advantage on the roll"),
    ("flat_base", "Flat base AC (no Dexterity)"),
    ("base_ability", "Base number plus an ability modifier (no Dexterity)"),
    ("resistance", "Resistance"),
    ("proficiency_times", "Proficiency bonus times the value (1 to 5)"),
    ("level_table", "From the feature's level table"),
]
PROFICIENCY_TIMES_MAX = 5
TEMP_HP_FIXED_MAX = 20
CASTER_AMOUNTS = [
    ("full_caster", "Full caster"),
    ("half_caster", "Half caster"),
    ("third_caster", "Third caster"),
    ("pact_magic", "Pact Magic"),
    ("no_slots", "No spell slots"),
]
AMOUNTS += CASTER_AMOUNTS
AMOUNT_KEYS = frozenset(key for key, _label in AMOUNTS)
CASTER_KEYS = frozenset(key for key, _label in CASTER_AMOUNTS)
_CASTER_TEXT = {
    "full_caster": "full caster",
    "half_caster": "half caster",
    "third_caster": "third caster",
    "pact_magic": "Pact Magic",
    "no_slots": "no slots",
}
VALUE_AMOUNTS = frozenset({"fixed", "per_level", "per_class_level"})

CONDITIONS = [
    ("always", "Always"),
    ("armor", "While wearing armor"),
    ("no_armor", "While wearing no armor"),
    ("no_shield", "While carrying no shield"),
    ("no_armor_no_shield", "While wearing no armor and carrying no shield"),
    ("no_heavy_armor", "While wearing no heavy armor"),
    (
        "light_or_no_armor_no_shield",
        "While wearing light or no armor and carrying no shield",
    ),
    ("while_on", "While the feature is on"),
]
CONDITION_KEYS = frozenset(key for key, _label in CONDITIONS)
_CONDITION_TEXT = {
    "armor": "while wearing armor",
    "no_armor": "while wearing no armor",
    "no_shield": "while carrying no shield",
    "no_armor_no_shield": "while wearing no armor and carrying no shield",
    "no_heavy_armor": "while wearing no heavy armor",
    "light_or_no_armor_no_shield": "while wearing light or no armor and carrying no shield",
    "while_on": "while the feature is on",
}
_WHILE_ON_TARGETS = frozenset(
    {
        "ability",
        "ac",
        "max_hp",
        "initiative",
        "passive_perception",
        "skill",
        "save",
        "spell_attack",
        "spell_dc",
    }
)

EFFECT_FIELDS = frozenset(
    {"id", "target", "key", "choose", "amount", "value", "ability", "cap", "condition", "with_save"}
)
CHOOSE_FIELDS = frozenset({"count", "from", "same_max"})
_ORDER = [
    "id",
    "target",
    "key",
    "choose",
    "amount",
    "value",
    "ability",
    "cap",
    "condition",
    "with_save",
]
_ID_RE = re.compile(r"^[a-z0-9]+$")


@dataclass(frozen=True)
class Target:
    """One kind of sheet number an effect can change."""

    key: str
    label: str
    keys: frozenset = frozenset()
    key_labels: dict = None
    cap: bool = False
    source_keys: bool = False

    def key_label(self, key):
        """Return the label for one of this target's keys."""
        return (self.key_labels or {}).get(key, key)


TARGETS = {}


def register_target(key, label, *, keys=frozenset(), key_labels=None, cap=False, source_keys=False):
    """Add a target. Raise ``ValueError`` when the key is already taken.

    ``source_keys`` marks a number with one key for each casting source of a character.
    An effect may leave its key blank and then counts on every key.
    """
    if key in TARGETS:
        raise ValueError(f"Target {key!r} is already registered.")
    TARGETS[key] = Target(key, label, frozenset(keys), dict(key_labels or {}), cap, source_keys)
    return TARGETS[key]


_ABILITY_LABELS = {key: label for key, _short, label in rules.ABILITIES}
register_target(
    "ability", "Ability score", keys=rules.ABILITY_KEYS, key_labels=_ABILITY_LABELS, cap=True
)
register_target("ac", "AC")
register_target("max_hp", "Max HP")
register_target("passive_perception", "Passive Perception")
register_target("initiative", "Initiative")
register_target(
    "skill",
    "Skill",
    keys=rules.SKILL_KEYS,
    key_labels={key: label for key, label, _ability in rules.SKILLS},
)
register_target("save", "Saving throw", keys=rules.SAVE_KEYS, key_labels=_ABILITY_LABELS)
register_target("ac_base", "AC without armor")
register_target(
    "spellcasting",
    "Spellcasting ability",
    keys=rules.ABILITY_KEYS,
    key_labels=_ABILITY_LABELS,
)
register_target("spell_attack", "Spell attack", source_keys=True)
register_target("spell_dc", "Spell save DC", source_keys=True)
register_target("cantrips_known", "Cantrips known", source_keys=True)
register_target("spells_prepared", "Spells prepared", source_keys=True)
register_target(
    "spell_slots",
    "Spell slots",
    keys={str(n) for n in range(1, 10)},
    key_labels={str(n): f"Level {n} slots" for n in range(1, 10)},
    source_keys=True,
)
register_target("pact_slots", "Pact slots")
register_target(
    "resistance", "Damage resistance", keys=rules.DAMAGE_TYPE_KEYS, key_labels=rules.DAMAGE_TYPES
)
register_target("temp_hp", "Temp HP")
register_target("speed", "Speed")
register_target(
    "attack",
    "Weapon attack",
    keys={"melee", "ranged"},
    key_labels={"melee": "Melee weapon attacks", "ranged": "Ranged weapon attacks"},
)
_WEAPON_TRAINING_LABELS = {
    "simple": "Simple weapons",
    "martial": "Martial weapons",
    "martial_light": "Martial weapons with Light",
    "martial_finesse_or_light": "Martial weapons with Finesse or Light",
    **{weapons.name_key(name): name for name in weapons.WEAPON_NAMES},
}
register_target(
    "weapon_training",
    "Weapon proficiency",
    keys=_WEAPON_TRAINING_LABELS,
    key_labels=_WEAPON_TRAINING_LABELS,
)
_ARMOR_TRAINING_LABELS = {
    "light": "Light armor",
    "medium": "Medium armor",
    "heavy": "Heavy armor",
    "shield": "Shields",
}
register_target(
    "armor_training",
    "Armor training",
    keys=_ARMOR_TRAINING_LABELS,
    key_labels=_ARMOR_TRAINING_LABELS,
)
_TEMP_HP_AMOUNTS = frozenset({"fixed", "proficiency_times"})
_AC_BASE_AMOUNTS = frozenset({"fixed", "ability_mod", "flat_base", "base_ability"})
_AC_BASE_CONDITIONS = frozenset({"no_armor", "no_armor_no_shield", "light_or_no_armor_no_shield"})


# These lists describe each option independently. The validator still checks pairs,
# source kinds and feature states.
_BONUS_AMOUNTS = ("fixed", "per_level", "per_class_level", "proficiency", "ability_mod")
TARGET_AMOUNTS = {
    **dict.fromkeys(
        (
            "ability",
            "ac",
            "max_hp",
            "passive_perception",
            "spell_attack",
            "spell_dc",
            "cantrips_known",
            "spells_prepared",
            "spell_slots",
            "pact_slots",
        ),
        _BONUS_AMOUNTS,
    ),
    "initiative": (*_BONUS_AMOUNTS, "advantage"),
    "skill": (*_BONUS_AMOUNTS, "proficient", "expertise", "proficient_or_expertise"),
    "save": (*_BONUS_AMOUNTS, "proficient", "advantage"),
    "ac_base": ("fixed", "ability_mod", "flat_base", "base_ability"),
    "spellcasting": tuple(key for key, _ in CASTER_AMOUNTS),
    "resistance": ("resistance",),
    "temp_hp": ("fixed", "proficiency_times"),
    "speed": ("fixed", "level_table"),
    "attack": ("fixed",),
    "weapon_training": ("proficient",),
    "armor_training": ("proficient",),
}
_ALL_CONDITIONS = tuple(key for key, _ in CONDITIONS)
_PASSIVE_CONDITIONS = tuple(key for key in _ALL_CONDITIONS if key != "while_on")
_ALWAYS = ("always",)
TARGET_CONDITIONS = {
    **dict.fromkeys(_WHILE_ON_TARGETS, _ALL_CONDITIONS),
    **dict.fromkeys(
        ("cantrips_known", "spells_prepared", "spell_slots", "pact_slots", "speed"),
        _PASSIVE_CONDITIONS,
    ),
    **dict.fromkeys(
        ("spellcasting", "resistance", "temp_hp", "attack", "weapon_training", "armor_training"),
        _ALWAYS,
    ),
    "ac_base": tuple(key for key in _ALL_CONDITIONS if key in _AC_BASE_CONDITIONS),
}
_FIELD_OVERRIDES = {("skill", ALL_SKILLS): (("proficient", "half_proficiency"), _ALWAYS)}
_VALUE_FIELDS = VALUE_AMOUNTS | {"flat_base", "base_ability", "proficiency_times"}
_ABILITY_FIELDS = ("ability_mod", "base_ability")
_WITH_SAVE = {"target": "ability", "amount": "fixed"}


def amounts_for(target_key, key):
    override = _FIELD_OVERRIDES.get((target_key, key))
    return override[0] if override else TARGET_AMOUNTS.get(target_key, ())


def conditions_for(target_key, key):
    override = _FIELD_OVERRIDES.get((target_key, key))
    return override[1] if override else TARGET_CONDITIONS.get(target_key, ())


def visible_fields(target_key, key, amount):
    """Return the fields used by this row, including any implied amount."""
    target = TARGETS.get(target_key)
    fields = {"target"}
    if target is None:
        return frozenset(fields)
    if target.keys:
        fields.add("key")
        if key == CHOICE:
            fields.add("choose")
    amounts = amounts_for(target_key, key)
    if len(amounts) == 1:
        amount = amounts[0]
    else:
        fields.add("amount")
    if amount in _VALUE_FIELDS:
        fields.add("value")
    if amount in _ABILITY_FIELDS:
        fields.add("ability")
    if target.cap:
        fields.add("cap")
    if conditions_for(target_key, key) != _ALWAYS:
        fields.add("condition")
    if target_key == _WITH_SAVE["target"] and key == CHOICE and amount == _WITH_SAVE["amount"]:
        fields.add("with_save")
    return frozenset(fields)


def field_rules():
    """Return the same rules as JSON-safe values for the editor."""
    return {
        "choice": CHOICE,
        "targets": {
            key: {
                "keys": bool(target.keys),
                "cap": target.cap,
                "amounts": list(TARGET_AMOUNTS[key]),
                "conditions": list(TARGET_CONDITIONS[key]),
            }
            for key, target in TARGETS.items()
        },
        "overrides": {
            f"{target}|{key}": {"amounts": list(amounts), "conditions": list(conditions)}
            for (target, key), (amounts, conditions) in _FIELD_OVERRIDES.items()
        },
        "value_amounts": sorted(_VALUE_FIELDS),
        "ability_amounts": list(_ABILITY_FIELDS),
        "with_save": _WITH_SAVE.copy(),
    }


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _next_id(used):
    n = 1
    while f"e{n}" in used:
        n += 1
    return f"e{n}"


def normalize(effects):
    """Return a new list with defaults and missing ids filled in.

    Non-list input comes back unchanged, so ``effect_errors`` can report it. A
    non-dict entry stays as it is for the same reason.
    """
    if not isinstance(effects, list):
        return effects
    used = {e["id"] for e in effects if isinstance(e, dict) and isinstance(e.get("id"), str)}
    result = []
    for effect in effects:
        if not isinstance(effect, dict):
            result.append(effect)
            continue
        item = dict(effect)
        if not item.get("id"):
            item["id"] = _next_id(used)
            used.add(item["id"])
        item.setdefault("target", "")
        item.setdefault("key", "")
        item.setdefault("amount", "fixed")
        item.setdefault("value", 0)
        item.setdefault("ability", "")
        item.setdefault("cap", None)
        item.setdefault("condition", "always")
        if item["key"] == CHOICE and isinstance(item.get("choose"), dict):
            choose = dict(item["choose"])
            choose.setdefault("from", [])
            choose.setdefault("same_max", 1)
            item["choose"] = choose
        ordered = {k: item[k] for k in _ORDER if k in item}
        ordered.update({k: v for k, v in item.items() if k not in ordered})
        result.append(ordered)
    return result


def choice_effects(effects):
    """Return the effects whose key is a player choice."""
    return [e for e in effects or [] if isinstance(e, dict) and e.get("key") == CHOICE]


def effect_errors(effects, *, source_kind, choice_kind="", state_name=""):
    """Check a list of effects. Return a list of messages, empty when valid.

    Args:
        effects: The stored list.
        source_kind: ``feat``, ``option`` or ``feature``.
        choice_kind: For a feature, its choice kind. A feature with a choice kind
            cannot hold a player choice, because its slots already hold the pick.
        state_name: The feature's state name. A ``while_on`` effect needs one.
    """
    if not isinstance(effects, list):
        return ["Effects must be a list."]
    errors = []
    if len(effects) > EFFECTS_MAX:
        errors.append(f"An item has at most {EFFECTS_MAX} effects.")
    seen_ids = set()
    for n, effect in enumerate(effects, start=1):
        for message in _one_effect_errors(effect, source_kind, choice_kind, seen_ids, state_name):
            errors.append(f"Effect {n}: {message}")
    return errors


_WEAPON_TARGETS = frozenset({"attack", "weapon_training"})
_TRAINING_TARGETS = frozenset({"armor_training"})


def _one_effect_errors(effect, source_kind, choice_kind, seen_ids, state_name=""):
    if not isinstance(effect, dict):
        return ["Not a valid effect."]
    errors = []
    unknown = sorted(str(k) for k in effect if k not in EFFECT_FIELDS)
    if unknown:
        errors.append(f"Unknown fields: {', '.join(unknown)}.")
    eid = effect.get("id")
    if not isinstance(eid, str) or not eid or len(eid) > ID_MAX or not _ID_RE.match(eid):
        errors.append(f"The id is 1 to {ID_MAX} characters of a-z and 0-9.")
    elif eid in seen_ids:
        errors.append("The id is used twice.")
    else:
        seen_ids.add(eid)

    target_key = effect.get("target")
    target = TARGETS.get(target_key) if isinstance(target_key, str) else None
    if target is None:
        errors.append("Unknown target.")
    amount = effect.get("amount")
    if not isinstance(amount, str) or amount not in AMOUNT_KEYS:
        errors.append("Unknown amount.")
        amount = None
    condition = effect.get("condition", "always")
    if not isinstance(condition, str) or condition not in CONDITION_KEYS:
        errors.append("Unknown condition.")

    key = effect.get("key", "")
    if target is not None:
        errors.extend(_key_errors(effect, target, key, choice_kind))
    if amount is not None:
        errors.extend(_amount_errors(effect, amount, target, condition))
    if condition == "while_on":
        errors.extend(_while_on_errors(target, amount, state_name))
    if target is not None and target.key == "ac_base":
        if amount is not None and amount not in _AC_BASE_AMOUNTS:
            errors.append(
                "AC without armor uses a fixed number, an ability modifier, a flat base "
                "or a base plus an ability modifier."
            )
        if condition not in _AC_BASE_CONDITIONS:
            errors.append(
                "AC without armor needs the condition no armor, no armor and no shield, "
                "or light or no armor and no shield."
            )
    if target is not None and target.key == "spellcasting" and condition != "always":
        errors.append("Spellcasting always applies.")
    if target is not None and target.key in _WEAPON_TARGETS:
        if condition != "always":
            errors.append("A weapon effect always applies.")
        wanted = "fixed" if target.key == "attack" else "proficient"
        if amount is not None and amount != wanted:
            errors.append(f"A {target.label.lower()} effect takes the amount {wanted}.")
    if target is not None and target.key in _TRAINING_TARGETS:
        if condition != "always":
            errors.append("An armor training effect always applies.")
        if amount is not None and amount != "proficient":
            errors.append("An armor training effect takes the amount proficient.")
    if (
        target is not None
        and target.key == "speed"
        and amount is not None
        and amount not in ("fixed", "level_table")
    ):
        errors.append("A speed effect takes the amount fixed or level_table.")
    if amount == "level_table":
        if target is not None and target.key != "speed":
            errors.append("The amount level_table works only on a speed effect.")
        if source_kind != "feature":
            errors.append("The amount level_table works only on a feature.")
    if target is not None and target.key == "resistance" and condition != "always":
        errors.append("Damage resistance always applies.")
    if target is not None and target.key == "temp_hp":
        errors.extend(_temp_hp_errors(effect, source_kind, amount, condition))
    cap = effect.get("cap")
    if cap is not None:
        if target is not None and not target.cap:
            errors.append("Only an ability effect has a cap.")
        elif not _is_int(cap) or not CAP_MIN <= cap <= CAP_MAX:
            errors.append(f"The cap is {CAP_MIN} to {CAP_MAX}.")
    if "with_save" in effect:
        errors.extend(_with_save_errors(effect, target, amount, condition))
    return errors


def _with_save_errors(effect, target, amount, condition):
    if effect["with_save"] is not True:
        return ["The save proficiency flag is true or left out."]
    choose = effect.get("choose")
    count = choose.get("count") if isinstance(choose, dict) else None
    fits = (
        target is not None
        and target.key == "ability"
        and effect.get("key") == "choice"
        and amount == "fixed"
        and count == 1
        and condition == "always"
    )
    if fits:
        return []
    return [
        "Save proficiency needs an ability effect with the key choice, the amount fixed, "
        "a choice of 1 and the condition always."
    ]


def _temp_hp_errors(effect, source_kind, amount, condition):
    errors = []
    if source_kind != "feature":
        errors.append("Temp HP is only for a feature.")
    if amount is not None and amount not in _TEMP_HP_AMOUNTS:
        errors.append("Temp HP uses a fixed number or the proficiency bonus times a value.")
    value = effect.get("value", 0)
    if amount == "fixed" and _is_int(value) and not 1 <= value <= TEMP_HP_FIXED_MAX:
        errors.append(f"Fixed temp HP is a whole number from 1 to {TEMP_HP_FIXED_MAX}.")
    if condition != "always":
        errors.append("Temp HP always applies.")
    return errors


def _key_errors(effect, target, key, choice_kind):
    errors = []
    if not isinstance(key, str):
        return ["The key is not valid."]
    if key == CHOICE:
        if target.key in _WEAPON_TARGETS:
            errors.append("A weapon effect cannot be a player choice.")
        elif target.key in _TRAINING_TARGETS:
            errors.append("An armor training effect cannot be a player choice.")
        elif not target.keys:
            errors.append("This target has no choice.")
        elif choice_kind:
            errors.append("A feature with a choice cannot also hold a player choice.")
        errors.extend(_choose_errors(effect.get("choose"), target))
        choose = effect.get("choose")
        if target.key == "spellcasting" and isinstance(choose, dict) and choose.get("count") != 1:
            errors.append("A spellcasting choice picks one ability.")
        return errors
    if "choose" in effect:
        errors.append("Choose is only for a player choice.")
    if key == ALL_SKILLS and target.key == "skill":
        if effect.get("amount") not in ("proficient", "half_proficiency"):
            errors.append("All skills takes the amount proficient or half_proficiency.")
        if effect.get("condition", "always") != "always":
            errors.append("All skills always applies.")
        return errors
    if target.keys:
        if key not in target.keys and not (key == "" and target.source_keys):
            errors.append(f"Unknown {target.label.lower()} key.")
    elif key:
        errors.append("This target has no key.")
    return errors


def _choose_errors(choose, target):
    if not isinstance(choose, dict):
        return ["A player choice needs a choose block."]
    errors = []
    unknown = sorted(str(k) for k in choose if k not in CHOOSE_FIELDS)
    if unknown:
        errors.append(f"Unknown choose fields: {', '.join(unknown)}.")
    count = choose.get("count")
    source = choose.get("from", [])
    same_max = choose.get("same_max", 1)
    count_ok = _is_int(count) and 1 <= count <= CHOOSE_COUNT_MAX
    if not count_ok:
        errors.append(f"The count is 1 to {CHOOSE_COUNT_MAX}.")
    if not isinstance(source, list):
        errors.append("The allowed keys must be a list.")
        source = None
    else:
        bad = [k for k in source if not isinstance(k, str) or k not in target.keys]
        if bad:
            errors.append("The allowed keys include an unknown key.")
        elif len(set(source)) != len(source):
            errors.append("The allowed keys repeat.")
    same_ok = _is_int(same_max) and 1 <= same_max and (not count_ok or same_max <= count)
    if not same_ok:
        errors.append("The most repeats is 1 up to the count.")
    elif count_ok and source and count > len(source) * same_max:
        errors.append("The count is more than the allowed keys can fill.")
    return errors


def _while_on_errors(target, amount, state_name):
    errors = []
    if not state_name:
        errors.append("While on needs a feature with a state name.")
    if target is not None and target.key not in _WHILE_ON_TARGETS:
        errors.append("While on does not work for this target.")
    if amount in ("proficient", "expertise", "proficient_or_expertise"):
        errors.append("While on does not work with proficiency or expertise.")
    return errors


def _amount_errors(effect, amount, target, condition="always"):
    errors = []
    value = effect.get("value", 0)
    if amount == "flat_base":
        if not _is_int(value) or not 1 <= value <= VALUE_MAX:
            errors.append(f"A flat base AC is a whole number from 1 to {VALUE_MAX}.")
    elif amount == "base_ability":
        if not _is_int(value) or not 1 <= value <= VALUE_MAX:
            errors.append(f"A base number is a whole number from 1 to {VALUE_MAX}.")
    elif amount == "proficiency_times":
        if not _is_int(value) or not 1 <= value <= PROFICIENCY_TIMES_MAX:
            errors.append(
                f"The proficiency multiple is a whole number from 1 to {PROFICIENCY_TIMES_MAX}."
            )
    elif amount in VALUE_AMOUNTS:
        low, high = VALUE_MIN, VALUE_MAX
        if target is not None and target.key == "speed":
            low, high = -movement.MAX_FEET, movement.MAX_FEET
        if not _is_int(value) or value == 0 or not low <= value <= high:
            errors.append(f"The value is a whole number from {low} to {high}, not 0.")
    elif value != 0 or not _is_int(value):
        errors.append("This amount has no value.")
    ability = effect.get("ability", "")
    if amount in ("ability_mod", "base_ability"):
        if not isinstance(ability, str) or ability not in rules.ABILITY_KEYS:
            errors.append("Choose an ability for the modifier.")
    elif ability != "":
        errors.append("The ability is only for an ability modifier.")
    target_key = target.key if target is not None else None
    if target is not None:
        if amount == "flat_base" and target_key != "ac_base":
            errors.append("A flat base is only for AC without armor.")
        if amount == "base_ability" and target_key != "ac_base":
            errors.append("A base plus an ability modifier is only for AC without armor.")
        if amount in CASTER_KEYS and target_key != "spellcasting":
            errors.append("Caster types are only for spellcasting.")
        if target_key == "spellcasting" and amount not in CASTER_KEYS:
            errors.append("Spellcasting takes a caster type.")
        if amount == "proficient" and target_key not in (
            "skill",
            "save",
            "weapon_training",
            "armor_training",
        ):
            errors.append(
                "Proficiency is only for a skill, a saving throw, weapon training or "
                "armor training."
            )
        if amount == "half_proficiency" and (
            target_key != "skill" or effect.get("key") != ALL_SKILLS
        ):
            errors.append("Half proficiency is only for the skill key all.")
        if amount == "expertise" and target_key != "skill":
            errors.append("Expertise is only for a skill.")
        if amount == "proficient_or_expertise" and target_key != "skill":
            errors.append("Proficiency or Expertise is only for a skill.")
        if amount == "advantage" and target_key == "save" and condition != "while_on":
            errors.append("Advantage on a save needs the condition while the feature is on.")
        elif amount == "advantage" and target_key not in ("initiative", "save"):
            errors.append("Advantage is only for initiative.")
        if amount == "proficiency_times" and target_key != "temp_hp":
            errors.append("Proficiency times is only for temp HP.")
        if amount == "resistance" and target_key != "resistance":
            errors.append("Resistance is only for damage resistance.")
        if target_key == "resistance" and amount != "resistance":
            errors.append("Damage resistance takes the resistance amount.")
    return errors


_NOUNS = {
    "ability": ("ability", "abilities"),
    "skill": ("skill", "skills"),
    "resistance": ("damage type", "damage types"),
}


def _noun(target, count):
    one, many = _NOUNS.get(target.key, ("save", "saves"))
    return one if count == 1 else many


def _subject(target, key):
    if key and key != CHOICE:
        label = target.key_label(key)
        return f"{label} save" if target.key == "save" else label
    return target.label


def describe(effect):
    """Return an effect in plain words, such as "Max HP +2 per level"."""
    target = TARGETS.get(effect.get("target"))
    if target is None:
        return "Unknown effect"
    amount = effect.get("amount", "fixed")
    value = effect.get("value", 0)
    condition = _CONDITION_TEXT.get(effect.get("condition", "always"), "")
    if effect.get("key") == CHOICE:
        text = _describe_choice(effect, target, amount, value)
    else:
        text = _describe_plain(effect, target, amount, value)
    return f"{text} {condition}" if condition else text


def _describe_plain(effect, target, amount, value):
    subject = _subject(target, effect.get("key", ""))
    if target.key == "ac_base":
        return _describe_ac_base(effect, amount, value)
    if target.key == "temp_hp":
        return f"Temp HP {_temp_hp_text(amount, value)}"
    if target.key == "spellcasting":
        return f"Spellcasting ability {subject}, {_CASTER_TEXT.get(amount, amount)}"
    if target.key == "weapon_training":
        return f"Proficiency with {subject}"
    if target.key == "armor_training":
        return f"Training with {subject}"
    if target.key == "attack":
        return f"{format_modifier(value)} to {subject}"
    if target.key == "skill" and effect.get("key") == ALL_SKILLS:
        if amount == "half_proficiency":
            return "Half your Proficiency Bonus on skills you are not proficient in"
        return "Proficiency in all skills"
    if amount == "proficient":
        return f"Proficiency in {subject}"
    if amount == "expertise":
        return f"Expertise in {subject}"
    if amount == "proficient_or_expertise":
        return f"Proficiency in {subject}, or Expertise if already proficient"
    if amount == "advantage":
        return f"Advantage on {subject} rolls"
    if amount == "resistance":
        return f"Resistance to {subject} damage"
    return f"{subject} {_amount_text(effect, amount, value)}"


def _temp_hp_text(amount, value):
    if amount == "proficiency_times":
        return f"{value} x proficiency bonus"
    return str(value)


def _describe_ac_base(effect, amount, value):
    if amount == "flat_base":
        return f"AC {value} without Dexterity"
    if amount == "base_ability":
        ability = _ABILITY_LABELS.get(effect.get("ability"), "ability")
        return f"AC {value} + {ability} modifier"
    if amount == "ability_mod":
        ability = _ABILITY_LABELS.get(effect.get("ability"), "ability")
        return f"AC 10 + Dexterity + {ability} modifier"
    return f"AC 10 + Dexterity {'+' if value >= 0 else MINUS} {abs(value)}"


def _amount_text(effect, amount, value):
    if amount == "per_level":
        return f"{format_modifier(value)} per level"
    if amount == "per_class_level":
        return f"{format_modifier(value)} per class level"
    if amount == "level_table":
        return "from the level table"
    if amount == "proficiency":
        return "+ proficiency bonus"
    if amount == "ability_mod":
        ability = _ABILITY_LABELS.get(effect.get("ability"), "ability")
        return f"+ {ability} modifier"
    return format_modifier(value)


def _describe_choice(effect, target, amount, value):
    choose = effect.get("choose") or {}
    count = choose.get("count", 1)
    noun = _noun(target, count)
    allowed = choose.get("from") or []
    if target.key == "spellcasting":
        labels = [target.key_label(k) for k in allowed or [k for k, _s, _l in rules.ABILITIES]]
        names = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + f" or {labels[-1]}"
        return f"Spellcasting ability: {names}, {_CASTER_TEXT.get(amount, amount)}"
    if amount == "proficient":
        text = f"Proficiency in {count} {noun}"
    elif amount == "expertise":
        text = f"Expertise in {count} {noun}"
    elif amount == "proficient_or_expertise":
        text = f"Proficiency in {count} {noun}, or Expertise if already proficient,"
    elif amount == "resistance":
        text = f"Resistance to {count} {noun}"
    elif amount in VALUE_AMOUNTS:
        text = f"{format_modifier(value)} to {count} {noun}"
        if count > 1 and amount == "fixed":
            text += f", at most {format_modifier(value * choose.get('same_max', 1))} to one"
    else:
        text = f"{_amount_text(effect, amount, value)} to {count} {noun}"
    if allowed:
        text += " from " + ", ".join(target.key_label(k) for k in allowed)
    if effect.get("with_save") is True:
        text += " and proficiency in its save"
    cap = effect.get("cap")
    if cap:
        text += f", max {cap}"
    return text


def chosen_keys(effect, parts):
    """Return the keys a player chose for a choice effect, or None.

    ``parts`` maps an effect id to a list of keys. None means the parts are missing
    or break the effect's ``choose`` block: wrong count, unknown key or too many repeats.
    """
    target = TARGETS.get(effect.get("target"))
    choose = effect.get("choose")
    if target is None or not isinstance(choose, dict):
        return None
    picked = (parts or {}).get(effect.get("id"))
    if not isinstance(picked, list) or len(picked) != choose.get("count"):
        return None
    allowed = set(choose.get("from") or target.keys)
    same_max = choose.get("same_max", 1)
    for key in picked:
        if not isinstance(key, str) or key not in allowed or picked.count(key) > same_max:
            return None
    return list(picked)
