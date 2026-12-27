"""Sheet numbers: each number with its base, effect lines and adjustment.

A sheet number is worked out from a base and the effects of the character's active
features and picks. Rules:

* Order: ability scores first, with caps. Then modifiers come from the worked scores.
  Then skills, saves, initiative, passive Perception, AC and max HP.
* A base is "hand" (the stored field, entered by hand) or "computed". Passive Perception
  is computed: 10 plus the worked Perception skill. On a hand base an
  effect adds only when it comes from a pick made after the switch
  (``pre_automation`` False). Other effects show "In the hand-entered number".
  On a computed base every effect adds.
* An effect with a condition other than "always" shows and adds nothing, until the
  worn state is known (a registered loader gives it) and the condition holds.
* A target with no base (such as ``ac_base``) is never computed. Its effects are read
  with ``Context.entries`` by the provider that owns it.
* A blank base gives a total of None. A blank score that an effect needs also gives None.
* The adjustment line comes last, after caps.

Epics 2 to 5 replace a base with ``register_base`` from their own ``ready()``. A
provider returns a ``Base`` or a (value, label) pair.
An ability effect that uses ``ability_mod`` reads the modifier of the base score.
"""

import dataclasses
import re
from dataclasses import dataclass, field
from types import MappingProxyType

from django.core.exceptions import ValidationError

from character_build import build as build_module
from character_options import effects as effect_rules
from character_options import feature_numbers, rules
from character_options.editions import EDITION_2014, club_edition
from core import request_memo
from player_characters.sheet import ability_modifier

HAND = "hand"
COMPUTED = "computed"
BY_HAND = "Entered by hand"
IN_HAND_NUMBER = "In the hand-entered number"
ADJUSTMENT_LABEL = "Adjustment"
NEEDS_WORKED_AC = "Counts when your AC is worked out. Use Work out my AC under Armor class."
_NEEDS = {
    "armor": "Needs worn armor",
    "no_armor": "Needs no armor",
    "no_shield": "Needs no shield",
    "no_armor_no_shield": "Needs no armor and no shield",
    "no_heavy_armor": "Needs no heavy armor",
    "light_or_no_armor_no_shield": "Needs light or no armor and no shield",
    "while_on": "Needs the feature on",
}
_PROFICIENCY_AMOUNTS = frozenset({"proficient", "expertise", "proficient_or_expertise"})
_ORDER = ["ability", "skill", "save", "initiative", "passive_perception", "ac", "max_hp"]


@dataclass(frozen=True)
class Line:
    """One line of a number's working. ``source`` is the model it came from, or None."""

    label: str
    amount: object
    detail: str = ""
    counted: bool = False
    source: object = None
    advantage: bool = False


@dataclass(frozen=True)
class SheetNumber:
    """A number with its working. ``total`` is None when it cannot be worked out."""

    target: str
    key: str
    label: str
    base: Line
    effects: tuple
    adjustment: object
    total: object
    base_kind: str
    advantage: bool = False


@dataclass(frozen=True)
class Change:
    """A number that moves: ``before`` and ``after`` are totals, or None for a dash."""

    label: str
    before: object
    after: object
    target: str = ""
    key: str = ""


@dataclass(frozen=True)
class Base:
    """What a base provider returns. ``lines`` are counted first, before the effects.

    ``kind`` overrides the registered kind of this number. Build it with keywords.
    ``new_levels`` maps a class pk to the count of levels that are not in a hand-entered
    number. A per-level effect on a hand base adds for those levels only. None means that
    every level is in the hand-entered number.
    """

    value: object
    label: str
    kind: object = None
    detail: str = ""
    lines: tuple = ()
    new_levels: object = None


@dataclass(frozen=True)
class Entry:
    """One effect on a target, for a provider that reads effects itself."""

    label: str
    amount: object
    effect: dict
    key: str
    source: object
    condition: str
    holds: object


@dataclass(frozen=True)
class Context:
    """What a base provider reads. ``worn`` is the worn state, or None when unknown."""

    character: object
    state: object
    scores: dict
    modifiers: dict
    bonus: int
    worked: dict = dataclasses.field(default_factory=dict)
    worn: object = None
    gathered: dict = field(default_factory=dict, repr=False, compare=False)
    on: frozenset = frozenset()

    def entries(self, target, key=""):
        """Return an ``Entry`` for each effect on a target, in build order."""
        found = []
        for source, effect, effect_key, multiple in self.gathered.get((target, key), ()):
            condition = effect.get("condition", "always")
            found.append(
                Entry(
                    source.obj.name,
                    _amount(self, source, effect, multiple),
                    effect,
                    effect_key,
                    source.obj,
                    condition,
                    condition_holds(condition, self.worn, on=self.on, state_key=_state_key(source)),
                )
            )
        return tuple(found)


@dataclass(frozen=True)
class _Source:
    """One feature, feat or option that holds effects, with its pick and parts."""

    obj: object
    feature: object
    slot: int
    pick: object
    parts: dict
    class_id: object

    @property
    def counts_on_hand(self):
        return self.pick is not None and not self.pick.pre_automation


_BASES = {}
_KEYS = {}
_WORN = [None]
_UNSET = object()


def register_base(target, provider, *, kind):
    """Set the base provider of a target. ``provider(ctx, key)`` gives a ``Base``.

    A (value, label) pair also works.

    Raises ``ValueError`` for an unknown target or kind.
    """
    if target not in effect_rules.TARGETS:
        raise ValueError(f"Unknown target {target!r}.")
    if kind not in (HAND, COMPUTED):
        raise ValueError(f"Unknown base kind {kind!r}.")
    _BASES[target] = (provider, kind)


def register_keys(target, keys_fn):
    """Give a target one key for each item of a character, such as a casting source.

    ``keys_fn(state)`` returns ``(key, label)`` pairs, where the label is the whole
    number label. No pairs means the character has no number of this target. An effect
    with a blank key on such a target counts on every key.

    Raises ``ValueError`` for an unknown target.
    """
    if target not in effect_rules.TARGETS:
        raise ValueError(f"Unknown target {target!r}.")
    _KEYS[target] = keys_fn


def base_kind(target, character):
    """Return the base kind of a target for this character.

    The ability base is hand while the character's ability method is blank.
    """
    if target == "ability":
        return HAND if not getattr(character, "ability_method", "") else COMPUTED
    return _BASES[target][1]


def register_worn(loader):
    """Set the worn-state loader. ``loader(character, state)`` gives the state or None."""
    _WORN[0] = loader


def _load_worn(character, state):
    loader = _WORN[0]
    return None if loader is None else loader(character, state)


def _state_key(source):
    """Return the state key of the feature that holds a source."""
    return f"state-{source.feature.pk}"


def condition_holds(condition, worn, *, on=frozenset(), state_key=""):
    """Return True or False for a condition, or None when the worn state is unknown.

    ``while_on`` holds when ``state_key`` is in ``on``, the set of states that are on.
    """
    if condition == "always":
        return True
    if condition == "while_on":
        return state_key in on
    if worn is None:
        return None
    return {
        "armor": worn.armor,
        "no_armor": not worn.armor,
        "no_shield": not worn.shield,
        "no_armor_no_shield": not worn.armor and not worn.shield,
        "no_heavy_armor": not getattr(worn, "heavy_armor", False),
        "light_or_no_armor_no_shield": not worn.shield
        and (
            not worn.armor or getattr(getattr(worn, "armor_item", None), "armor_dex", "") == "full"
        ),
    }[condition]


def _as_base(result):
    return result if isinstance(result, Base) else Base(value=result[0], label=result[1])


def _ability(ctx, key):
    from character_build.ability_methods import BASE_LABELS

    method = getattr(ctx.character, "ability_method", "")
    return Base(
        getattr(ctx.character, key),
        BASE_LABELS.get(method, BY_HAND),
        base_kind("ability", ctx.character),
    )


def _passive_perception(ctx, key):
    skill = ctx.worked.get(("skill", "perception"))
    if skill is None or skill.total is None:
        return None, "10 + Perception"
    return 10 + skill.total, "10 + Perception"


def _initiative(ctx, key):
    return ctx.modifiers.get("dexterity"), "Dexterity modifier"


def _skill(ctx, key):
    ability = next(a for k, _label, a in rules.SKILLS if k == key)
    mod = ctx.modifiers.get(ability)
    if mod is None:
        return None, "Modifier and proficiency"
    prof = build_module.proficiencies(ctx.character, build=ctx.state).skills.get(key)
    factor = 2 if prof is not None and prof.level == "expertise" else 1 if prof else 0
    return mod + factor * ctx.bonus, "Modifier and proficiency"


def _save(ctx, key):
    mod = ctx.modifiers.get(key)
    if mod is None:
        return None, "Modifier and proficiency"
    profs = build_module.proficiencies(ctx.character, build=ctx.state)
    return mod + (ctx.bonus if key in profs.saves else 0), "Modifier and proficiency"


def _speed(ctx, key):
    species = getattr(ctx.character, "species_option", None)
    if species is None:
        return Base(None, "Species", detail="Choose a species to see a speed.")
    label = f"Species: {species.name}"
    if species.speed is None:
        return Base(None, label, detail="The club has not set a speed for this species.")
    return Base(species.speed, label)


def _stored(field):
    def provider(ctx, key):
        return getattr(ctx.character, field), BY_HAND

    return provider


register_base("ability", _ability, kind=HAND)
register_base("ac", _stored("armor_class"), kind=HAND)
register_base("max_hp", _stored("max_hp"), kind=HAND)
register_base("passive_perception", _passive_perception, kind=COMPUTED)
register_base("initiative", _initiative, kind=COMPUTED)
register_base("skill", _skill, kind=COMPUTED)
register_base("save", _save, kind=COMPUTED)
register_base("speed", _speed, kind=COMPUTED)


def _number_label(target, key, labels=None):
    spec = effect_rules.TARGETS[target]
    if labels and key in labels:
        return labels[key]
    if not key:
        return spec.label
    label = spec.key_label(key)
    return f"{label} save" if target == "save" else label


def _class_id(feature):
    if feature.character_class_id is not None:
        return feature.character_class_id
    if feature.subclass_id is not None:
        return feature.subclass.character_class_id
    return None


def _sources(state):
    """Return every source with effects: granted features first, then picks."""
    found = []
    for feature in state.features:
        row = state.parts_slots.get(feature.pk)
        parts = row.parts if row is not None and not feature.choice_kind else {}
        if feature.effects:
            found.append(_Source(feature, feature, 0, None, parts or {}, _class_id(feature)))
    for slot in state.slots:
        pick = slot.pick
        if pick is None:
            continue
        obj = pick.feat if slot.feature.choice_kind == "feat" else pick.option
        if obj is not None and obj.effects:
            found.append(
                _Source(
                    obj, slot.feature, slot.slot, pick, pick.parts or {}, _class_id(slot.feature)
                )
            )
    return found


def _expand(effect, parts):
    """Return (key, multiple) pairs of an effect, or None when a choice has no valid parts."""
    if effect.get("key") != effect_rules.CHOICE:
        return [(effect.get("key", ""), 1)]
    keys = effect_rules.chosen_keys(effect, parts)
    if keys is None:
        return None
    return [(key, keys.count(key)) for key in dict.fromkeys(keys)]


def _level_in(state, class_id):
    for entry in state.levels:
        if entry.character_class.pk == class_id:
            return entry.level
    return state.total


def _table_amount(ctx, source):
    """Return the first whole number in the first column of the level table row, or 0."""
    level = ctx.state.total if source.class_id is None else _level_in(ctx.state, source.class_id)
    row = feature_numbers.level_row(getattr(source.obj, "level_table", None), level)
    match = re.search(r"\d+", str(row["values"][0])) if row and row.get("values") else None
    return int(match.group()) if match else 0


def _amount(ctx, source, effect, multiple):
    """Return an effect's amount for a character, or None when a blank score blocks it."""
    amount = effect["amount"]
    value = effect.get("value", 0)
    if amount == "half_proficiency":
        return ctx.bonus // 2
    if amount == "flat_base":
        return value
    if amount == "fixed":
        return value * multiple
    if amount == "per_level":
        return value * ctx.state.total * multiple
    if amount == "per_class_level":
        level = (
            ctx.state.total if source.class_id is None else _level_in(ctx.state, source.class_id)
        )
        return value * level * multiple
    if amount == "level_table":
        return _table_amount(ctx, source) * multiple
    if amount == "proficiency":
        return ctx.bonus * multiple
    if amount == "base_ability":
        mod = ctx.modifiers.get(effect.get("ability"))
        return None if mod is None else value + mod
    if amount == "ability_mod":
        mod = ctx.modifiers.get(effect.get("ability"))
        return None if mod is None else mod * multiple
    return None


def _gather(state):
    """Return {(target, key): [(source, effect, key, multiple)]} in build order."""
    gathered = {}
    for source in _sources(state):
        for effect in source.obj.effects:
            if effect.get("amount") in _PROFICIENCY_AMOUNTS:
                continue
            for key, multiple in _expand(effect, source.parts) or ():
                gathered.setdefault((effect["target"], key), []).append(
                    (source, effect, key, multiple)
                )
    # Half proficiency is a bonus, not a proficiency grant. Count only the first source.
    all_skills = gathered.pop(("skill", effect_rules.ALL_SKILLS), ())
    if all_skills:
        character = state.character
        trained = build_module.proficiencies(character, build=state).skills
        for key in rules.SKILL_KEYS - trained.keys():
            gathered.setdefault(("skill", key), []).append(all_skills[0])
        if (character.rules_edition or club_edition(character.club)) == EDITION_2014:
            source, effect, _, multiple = all_skills[0]
            gathered.setdefault(("initiative", ""), []).append((source, effect, "", multiple))
    return gathered


def _while_note(source, effect, key):
    """Return the note of a while-on effect that is off: "While Shifted: AC +1"."""
    text = effect_rules.describe(
        {k: v for k, v in effect.items() if k not in ("choose", "condition")} | {"key": key}
    )
    return f"While {source.feature.state_name}: {text}"


def _needs(condition, holds):
    """The note for a held-back effect: unknown worn state points to Work out my AC."""
    return NEEDS_WORKED_AC if holds is None else _NEEDS[condition]


def _line(ctx, kind, entry, new_levels=None):
    source, effect, key, multiple = entry
    amount = _amount(ctx, source, effect, multiple)
    detail = effect_rules.describe(
        {k: v for k, v in effect.items() if k != "choose"} | {"key": key}
    )
    if effect["amount"] == "half_proficiency" and not key:
        detail = "Half your Proficiency Bonus on initiative"
    if multiple > 1:
        detail += f" (chosen {multiple} times)"
    condition = effect.get("condition", "always")
    holds = condition_holds(condition, ctx.worn, on=ctx.on, state_key=_state_key(source))
    if condition == "while_on" and holds is not True:
        return Line(
            source.obj.name,
            amount,
            _while_note(source, effect, key),
            False,
            source.obj,
            advantage=effect["amount"] == "advantage",
        )
    if effect["amount"] == "advantage":
        if condition != "always" and holds is not True:
            return Line(source.obj.name, None, _needs(condition, holds), False, source.obj)
        return Line(source.obj.name, None, detail, True, source.obj, advantage=True)
    if condition != "always" and holds is not True:
        return Line(source.obj.name, amount, _needs(condition, holds), False, source.obj)
    if kind == HAND and not source.counts_on_hand and condition != "while_on":
        if new_levels is not None and effect["amount"] in ("per_level", "per_class_level"):
            count = (
                sum(new_levels.values())
                if source.class_id is None or effect["amount"] == "per_level"
                else new_levels.get(source.class_id, 0)
            )
            amount = effect.get("value", 0) * multiple * count
            noun = "level" if count == 1 else "levels"
            return Line(
                source.obj.name,
                amount,
                f"For {count} {noun} after the hand-entered number",
                True,
                source.obj,
            )
        return Line(source.obj.name, None, IN_HAND_NUMBER, False, source.obj)
    return Line(source.obj.name, amount, detail, True, source.obj)


def _worked(ctx, target, key, gathered, state, bases=None, labels=None):
    provider, kind = (bases or _BASES).get(target) or _BASES[target]
    base = _as_base(provider(ctx, key))
    kind = base.kind or kind
    value = base.value
    lines = list(base.lines)
    total = value
    for line in lines:
        if line.counted:
            total = None if total is None or line.amount is None else total + line.amount
    entries = gathered.get((target, key), ())
    if target in _KEYS and key:
        entries = [*entries, *gathered.get((target, ""), ())]
    for entry in entries:
        line = _line(ctx, kind, entry, base.new_levels)
        if line.advantage:
            lines.append(line)
            continue
        cap = entry[1].get("cap")
        if line.counted and cap and total is not None and line.amount is not None:
            allowed = max(0, min(line.amount, cap - total)) if line.amount > 0 else line.amount
            if allowed < line.amount:
                line = dataclasses.replace(
                    line, amount=allowed, detail=f"{line.detail}, capped at {cap}"
                )
        lines.append(line)
        if line.counted:
            total = None if total is None or line.amount is None else total + line.amount
    adjustment = None
    row = state.adjustments.get((target, key))
    if row is not None:
        adjustment = Line(ADJUSTMENT_LABEL, row.amount, row.note, True, row)
        total = None if total is None else total + row.amount
    return SheetNumber(
        target,
        key,
        _number_label(target, key, labels),
        Line(base.label, value, base.detail, True),
        tuple(lines),
        adjustment,
        total,
        kind,
        any(line.advantage and line.counted for line in lines),
    )


def _keys_of(target, state=None):
    spec = effect_rules.TARGETS[target]
    if target in _KEYS:
        return [key for key, _label in _KEYS[target](state)]
    if target == "ability":
        return [key for key, _short, _label in rules.ABILITIES]
    if target == "skill":
        return [key for key, _label, _ability in rules.SKILLS]
    if target == "save":
        return [key for key, _label in rules.SAVES]
    return sorted(spec.keys) or [""]


def _compute(state, bases=None, *, worn=_UNSET, on=frozenset()):
    """Work out every sheet number from a build state. Reads no memo.

    ``bases`` maps a target to a (provider, kind) pair that replaces its registered base.
    ``worn`` is the worn state. When not given, the registered loader gives it.
    ``on`` is the set of state keys that are on. The sheet passes none.
    """
    character = state.character
    if worn is _UNSET:
        worn = _load_worn(character, state)
    bonus = build_module.proficiency_bonus(state.total)
    gathered = _gather(state)
    blank = Context(character, state, {}, {}, bonus, worn=worn, gathered=gathered, on=on)
    base_scores = {
        key: _as_base(_BASES["ability"][0](blank, key)).value for key in _keys_of("ability")
    }
    ctx = Context(
        character,
        state,
        dict(base_scores),
        {k: ability_modifier(v) for k, v in base_scores.items()},
        bonus,
        worn=worn,
        gathered=gathered,
        on=on,
    )
    result = {}
    for key in _keys_of("ability"):
        result[("ability", key)] = _worked(ctx, "ability", key, gathered, state)
    scores = {key: result[("ability", key)].total for key in _keys_of("ability")}
    ctx = Context(
        character,
        state,
        scores,
        {k: ability_modifier(v) for k, v in scores.items()},
        bonus,
        result,
        worn,
        gathered,
        on,
    )
    targets = [t for t in _ORDER if t in _BASES and t != "ability"]
    targets += [t for t in _BASES if t not in _ORDER]
    for target in targets:
        labels = dict(_KEYS[target](state)) if target in _KEYS else None
        for key in labels if labels is not None else _keys_of(target):
            result[(target, key)] = _worked(ctx, target, key, gathered, state, bases, labels)
    return result


def _memo_key(character):
    return (
        "sheet_numbers",
        character.pk,
        character.level,
        character.class_option_id,
        character.char_class,
        character.species_option_id,
        character.background_option_id,
        character.rules_edition,
        getattr(character, "ability_method", ""),
        character.strength,
        character.dexterity,
        character.constitution,
        character.intelligence,
        character.wisdom,
        character.charisma,
        character.armor_class,
        character.max_hp,
        character.perception_bonus,
    )


def sheet_numbers(character, *, build=None, worn=_UNSET):
    """Return every sheet number as a dict keyed ``(target, key)``.

    Memoised per GET request, under the key of ``load_build`` and the stored number
    fields. A snapshot that is not the request's own build is never memoised.
    A ``worn`` state (or None for unknown) replaces the loader's and is never memoised.
    """
    state = build if build is not None else build_module.load_build(character)
    if worn is not _UNSET:
        return _compute(state, worn=worn)
    if getattr(character, "pk", None) is None or not request_memo.is_active():
        return _compute(state)
    if state is not build_module.load_build(character):
        return _compute(state)
    return request_memo.memo(_memo_key(character), lambda: MappingProxyType(_compute(state)))


def sheet_number(character, target, key="", *, build=None):
    """Return one ``SheetNumber``."""
    return sheet_numbers(character, build=build)[(target, key)]


def hand_rule_total(character, target, value, *, build=None):
    """Return the total of a keyless number under the hand rule with base ``value``."""
    state = build if build is not None else build_module.load_build(character)
    bases = {target: (lambda ctx, key: (value, BY_HAND), HAND)}
    return _compute(state, bases)[(target, "")].total


def ability_scores(character, *, build=None):
    """Return the six worked ability scores: key to int, or None for a blank score."""
    numbers = sheet_numbers(character, build=build)
    return {key: numbers[("ability", key)].total for key in _keys_of("ability")}


def _would_count(source, effect, character):
    """Return True when a choice effect would apply if its parts were set."""
    if effect["target"] in ("spellcasting", "resistance") or effect.get("with_save") is True:
        return True
    if effect["target"] not in _BASES or effect.get("condition", "always") != "always":
        return False
    if effect.get("amount") == "advantage":
        return False
    if effect.get("amount") in _PROFICIENCY_AMOUNTS:
        return True
    kind = base_kind(effect["target"], character)
    return kind == COMPUTED or source.counts_on_hand


def target_effects(state, target):
    """Return ``(source, effect, key)`` for each effect on a target, in build order.

    ``source`` has ``obj`` (the feature, feat or option), ``feature``, ``pick`` and
    ``class_id``. ``key`` is the effect key, or the key a player chose for a choice
    effect. It is None for a choice that has no valid parts yet.
    """
    found = []
    for source in _sources(state):
        for effect in source.obj.effects:
            if effect.get("target") != target:
                continue
            if effect.get("key") == effect_rules.CHOICE:
                keys = effect_rules.chosen_keys(effect, source.parts)
                found.append((source, effect, keys[0] if keys else None))
            else:
                found.append((source, effect, effect.get("key", "")))
    return found


def pending_sources(state):
    """Return (source, feature, slot, effect ids) for choices that lack valid parts."""
    pending = []
    for source in _sources(state):
        ids = tuple(
            effect["id"]
            for effect in effect_rules.choice_effects(source.obj.effects)
            if effect_rules.chosen_keys(effect, source.parts) is None
            and _would_count(source, effect, state.character)
        )
        if ids:
            pending.append((source.obj, source.feature, source.slot, ids))
    return pending


def validate_parts(character, source, parts, *, build=None):
    """Check the parts of a pick and return the cleaned dict.

    Args:
        source: The Feat, FeatureOption or OptionFeature that holds the choice effects.
        parts: effect id to list of keys.

    Raises:
        ValidationError: with every message. Also refuses parts that push an ability
            score past the effect's cap.
    """
    messages = []
    choices = effect_rules.choice_effects(source.effects)
    state = build if build is not None else _state_of(character)
    blocked = blocked_part_keys(character, source, build=state)
    known = {effect["id"] for effect in choices}
    for extra in sorted(set(parts or {}) - known):
        messages.append(f"Unknown choice {extra}.")
    cleaned = {}
    numbers = sheet_numbers(character, build=state)
    for effect in choices:
        keys = effect_rules.chosen_keys(effect, parts)
        label = effect_rules.describe(effect)
        if keys is None:
            messages.append(f"{label}: the choice is not complete.")
            continue
        cleaned[effect["id"]] = keys
        messages.extend(_save_taken_messages(keys, blocked.get(effect["id"], ())))
        cap = effect.get("cap")
        if effect["target"] != "ability" or not cap or effect.get("amount") != "fixed":
            continue
        for key in dict.fromkeys(keys):
            number = numbers[("ability", key)]
            if number.total is None:
                continue
            own = sum(
                line.amount or 0
                for line in number.effects
                if line.counted and line.source == source
            )
            increase = effect.get("value", 0) * keys.count(key)
            if number.total - own + increase > cap:
                messages.append(f"{number.label} would pass {cap}. Choose another ability.")
    if messages:
        raise ValidationError(messages)
    return cleaned


def blocked_part_keys(character, source, *, build=None):
    """Return ``{effect id: set of ability keys}`` a ``with_save`` choice may not pick.

    A key is blocked when another source already gives proficiency in that save.
    The pick screen and ``validate_parts`` both use this.
    """
    ids = [
        effect["id"]
        for effect in effect_rules.choice_effects(source.effects)
        if effect.get("with_save") is True
    ]
    if not ids:
        return {}
    saves = build_module.proficiencies(character, build=build).saves
    taken = {key for key, names in saves.items() if any(name != source.name for name in names)}
    return {effect_id: set(taken) for effect_id in ids}


def _save_taken_messages(keys, taken):
    labels = {key: label for key, _short, label in rules.ABILITIES}
    return [
        f"You already have proficiency in {labels.get(key, key)} saves. Choose another ability."
        for key in dict.fromkeys(keys)
        if key in taken
    ]


def _state_of(character):
    return build_module.load_build(character)


def preview(character, feature, slot, value, parts=None, *, build=None):
    """Return a ``Change`` for each number that moves if this pick were made.

    Writes nothing. The pick goes in an unsaved ``CharacterChoice`` with
    ``pre_automation`` False. A new subclass pick does not add the subclass's features.
    ``feature`` with no choice kind holds parts only: pass ``value=None``.
    """
    state = build if build is not None else _state_of(character)
    before = _compute(state)
    after = _compute(_with_pick(character, state, feature, slot, value, parts))
    return _changes(before, after)


def _with_pick(character, state, feature, slot, value, parts=None):
    """Return a copy of a build state with one unsaved pick in it. Writes nothing."""
    from character_build import choices
    from character_build.models import CharacterChoice

    pick = CharacterChoice(
        character=character,
        feature=feature,
        slot=slot,
        parts=dict(parts or {}),
        pre_automation=False,
    )
    if feature.choice_kind:
        choices._set_value(pick, feature, value)
        replaced = False
        slots = []
        for existing in state.slots:
            if (existing.feature.pk, existing.slot) == (feature.pk, slot):
                existing = dataclasses.replace(existing, pick=pick)
                replaced = True
            slots.append(existing)
        if not replaced:
            slots.append(build_slot(feature, slot, pick))
        picks = dict(state.picks)
        picks[(feature.pk, slot)] = pick
        changed = dataclasses.replace(state, slots=tuple(slots), picks=MappingProxyType(picks))
    else:
        parts_slots = dict(state.parts_slots)
        parts_slots[feature.pk] = pick
        changed = dataclasses.replace(state, parts_slots=MappingProxyType(parts_slots))
    return changed


def _changes(before, after):
    changes = []
    for key, number in after.items():
        old = before[key].total if key in before else None
        if old != number.total:
            changes.append(Change(number.label, old, number.total, number.target, number.key))
    return changes


def numbers_with(character, *, build=None, on=frozenset(), pick=None):
    """Return every sheet number with some states on and one unsaved pick made.

    ``pick`` is ``(feature, value)``. Writes nothing and is never memoised.
    """
    state = build if build is not None else _state_of(character)
    if pick is not None:
        feature, value = pick
        state = _with_pick(character, state, feature, 0, value)
    return _compute(state, on=frozenset(on))


def build_slot(feature, slot, pick):
    """Return a ``ChoiceSlot`` for a pick on a slot the snapshot lacks."""
    return build_module.ChoiceSlot(feature, slot, pick, True)


__all__ = [
    "Base",
    "Change",
    "Context",
    "Entry",
    "Line",
    "SheetNumber",
    "ability_scores",
    "base_kind",
    "condition_holds",
    "hand_rule_total",
    "numbers_with",
    "preview",
    "register_base",
    "register_worn",
    "sheet_number",
    "register_keys",
    "sheet_numbers",
    "target_effects",
    "validate_parts",
]
