"""Build a read-only character sheet from plain input and the club catalog."""

import json
import re
from copy import copy
from dataclasses import asdict, dataclass, field, replace
from enum import Enum

from django.core.exceptions import ValidationError
from django.db import connection

from character_ac.ac import worn_loader
from character_ac.models import CharacterAc
from character_ac.worn import Worn
from character_options import effects, rules
from character_options.editions import EDITION_LABELS, club_edition
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from items.models import Item
from player_characters.classes import ClassRow, multiclassing_enabled
from player_characters.models import Character
from player_characters.sheet import format_modifier
from spells import casting, grants

from . import ability_methods, ability_scores, build, choices, feature_numbers, hit_points, numbers
from .models import CharacterChoice, HitPointLevel

_SCORE_KEYS = dict(
    zip(("str", "dex", "con", "int", "wis", "cha"), ability_methods.ability_keys(), strict=True)
)
_VALUE_MODELS = {"feat": Feat, "option": FeatureOption, "subclass": Subclass, "mastery": Item}


@dataclass(frozen=True)
class ClassPick:
    class_id: int
    level: int
    subclass_id: int | None = None


@dataclass(frozen=True)
class ChoicePick:
    feature_id: int
    slot: int = 0
    value: str | None = None
    parts: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class PreviewInput:
    classes: tuple[ClassPick, ...]
    species_id: int | None = None
    background_id: int | None = None
    edition: str = ""
    ability_method: str = "free"
    scores: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_SCORE_KEYS.values(), 10))
    choices: tuple[ChoicePick, ...] = ()


class Scope(Enum):
    STAFF = "staff"
    PLAYER = "player"


class PreviewError(Exception):
    """The supplied build cannot be previewed."""


class PreviewWriteError(RuntimeError):
    """Preview code attempted to execute a statement other than SELECT."""


@dataclass(frozen=True)
class PreviewSheet:
    total_level: int
    proficiency_bonus: int
    class_levels: tuple[dict, ...]
    abilities: dict
    saves: tuple[dict, ...]
    skills: tuple[dict, ...]
    tools: tuple[dict, ...]
    features: tuple[dict, ...]
    pending_choices: tuple[dict, ...]
    pending_parts: tuple[dict, ...]
    sheet_numbers: tuple[dict, ...]
    ac: int | None
    max_hp: int | None
    hit_points: dict
    spellcasting: dict
    warnings: tuple[str, ...]

    def as_dict(self):
        """Return a JSON-safe copy, with lists in place of tuples."""
        return json.loads(json.dumps(asdict(self)))


def _refuse_writes(execute, sql, params, many, context):
    if not re.match(r"\s*(?:\(\s*)*SELECT\b", sql, re.IGNORECASE):
        raise PreviewWriteError("Character preview may only execute SELECT statements.")
    return execute(sql, params, many, context)


def refuse_writes():
    """Guard database queries during preview assembly."""
    return connection.execute_wrapper(_refuse_writes)


def _integer(value, label, *, minimum=1):
    if type(value) is not int and not isinstance(value, str):
        raise PreviewError(f"{label} must be a whole number.")
    try:
        result = int(value)
    except ValueError as error:
        raise PreviewError(f"{label} must be a whole number.") from error
    if not minimum <= result <= 2**63 - 1:
        raise PreviewError(f"{label} is out of range.")
    return result


def from_params(querydict):
    """Read the preview query format from a QueryDict or a dict of lists."""
    getlist = getattr(querydict, "getlist", lambda key: querydict.get(key, []))

    def last(key, default=""):
        values = getlist(key)
        return values[-1] if values else default

    def optional_id(key):
        return _integer(last(key), key.capitalize()) if last(key) else None

    classes = []
    for raw in getlist("class"):
        fields = raw.split(":")
        if len(fields) not in (2, 3):
            raise PreviewError("Use <id>:<level>[:<subclass id>].")
        subclass_id = _integer(fields[2], "Subclass ID") if len(fields) == 3 else None
        classes.append(
            ClassPick(_integer(fields[0], "Class ID"), _integer(fields[1], "Level"), subclass_id)
        )
    picks = {}
    parts = {}
    for key, size in (("pick", 3), ("parts", 4)):
        for raw in getlist(key):
            fields = raw.split(":")
            if len(fields) != size:
                raise PreviewError(
                    f"The {key} part of this link is broken. Start the preview again from the form."
                )
            slot = (_integer(fields[0], "Feature ID"), _integer(fields[1], "Slot", minimum=0))
            if key == "pick":
                if slot in picks:
                    raise PreviewError("A choice slot appears twice.")
                picks[slot] = fields[2] or None
            else:
                effects = parts.setdefault(slot, {})
                if not fields[2] or fields[2] in effects:
                    raise PreviewError("Give each effect ID once per slot.")
                effects[fields[2]] = fields[3].split(",") if fields[3] else []
    scores = {
        key: _integer(last(param) or 10, key.capitalize()) for param, key in _SCORE_KEYS.items()
    }
    return PreviewInput(
        tuple(classes),
        optional_id("species"),
        optional_id("background"),
        last("edition"),
        last("method", "free"),
        scores,
        tuple(ChoicePick(*slot, picks.get(slot), parts.get(slot, {})) for slot in picks | parts),
    )


def to_params(inp):
    """Return a dict of lists for urlencode with doseq=True."""
    params = {
        "class": [
            f"{row.class_id}:{row.level}" + (f":{row.subclass_id}" if row.subclass_id else "")
            for row in inp.classes
        ],
        "edition": [inp.edition],
        "method": [inp.ability_method],
        **{param: [str(inp.scores.get(key, 10))] for param, key in _SCORE_KEYS.items()},
    }
    for key, value in (("species", inp.species_id), ("background", inp.background_id)):
        if value is not None:
            params[key] = [str(value)]
    if inp.choices:
        params["pick"] = [f"{p.feature_id}:{p.slot}:{p.value or ''}" for p in inp.choices]
        params["parts"] = [
            f"{p.feature_id}:{p.slot}:{effect}:{','.join(keys)}"
            for p in inp.choices
            for effect, keys in p.parts.items()
        ]
    return params


def _pick_value(pick):
    return pick.skill or pick.feat_id or pick.option_id or pick.subclass_id or pick.weapon_id


def from_character(character):
    """Copy a saved character's listed classes, base scores and active choices."""
    state = build.load_build(character)
    if not state.levels or not state.levels[0].is_first:
        raise PreviewError("Choose a listed first class to preview this character.")
    picks = [
        s.pick for s in state.slots if s.pick is not None and s.feature.choice_kind != "subclass"
    ]
    picks.extend(state.parts_slots.values())
    return PreviewInput(
        classes=tuple(
            ClassPick(
                row.character_class.pk,
                row.level,
                getattr(state.chosen_subclasses.get(row.character_class.pk), "pk", None),
            )
            for row in state.levels
        ),
        species_id=character.species_option_id,
        background_id=character.background_option_id,
        edition=character.rules_edition,
        ability_method=character.ability_method,
        scores={key: getattr(character, key) or 10 for key in _SCORE_KEYS.values()},
        choices=tuple(
            ChoicePick(
                p.feature_id,
                p.slot,
                str(value) if (value := _pick_value(p)) else None,
                p.parts or {},
            )
            for p in picks
        ),
    )


def enabled_methods(club):
    """Return the ability score methods the club switched on, in METHODS order."""
    ruleset = ability_scores.rules_for(club)
    return [m for m in ability_methods.METHODS if getattr(ruleset, f"{m}_on")]


def _scores(club, inp, scope):
    method = inp.ability_method
    if method not in ability_methods.METHODS and method != "":
        raise PreviewError("Choose an ability score method.")
    scores = {}
    for key in _SCORE_KEYS.values():
        value = inp.scores.get(key, 10)
        scores[key] = _integer(10 if value in (None, "") else value, key.capitalize())
        if scores[key] > 30:
            raise PreviewError(f"{key.capitalize()} must be 1 to 30.")
    if scope is Scope.PLAYER:
        ruleset = ability_scores.rules_for(club)
        enabled = enabled_methods(club)
        if method not in enabled:
            raise PreviewError("Choose an enabled ability score method.")
        if method == "roll":
            if not all(3 <= score <= 18 for score in scores.values()):
                raise PreviewError("Use scores from 3 to 18 when rolling.")
        else:
            try:
                scores = ability_methods.validate(method, scores, rules=ruleset)
            except ValidationError as error:
                raise PreviewError(" ".join(error.messages)) from error
    return scores


def _lookup(club, model, ids):
    ids = {_integer(pk, "Option ID") for pk in ids if pk is not None}
    rows = model.objects.for_club(club).in_bulk(ids)
    if missing := ids - rows.keys():
        raise PreviewError(f"No such option: {model._meta.verbose_name} {min(missing)}.")
    return rows


def _visible(row, scope, edition, warnings):
    if row is None or scope is Scope.STAFF:
        return row
    active = not row.retired if isinstance(row, Item) else row.is_active
    if not active:
        warnings.append(f"{row.name} is archived and was left out.")
        return None
    if getattr(row, "edition", "") not in ("", edition):
        warnings.append(f"{row.name} belongs to another edition and was left out.")
        return None
    return row


def _resolved_classes(club, inp, scope, edition, warnings):
    ids = [_integer(p.class_id, "Class ID") for p in inp.classes]
    levels = [_integer(p.level, "Class level") for p in inp.classes]
    if not ids or len(ids) != len(set(ids)) or sum(levels) > 20:
        raise PreviewError("Choose distinct classes with a total level from 1 to 20.")
    classes = _lookup(club, CharacterClass, ids)
    subclass_ids = [
        _integer(p.subclass_id, "Subclass ID") if p.subclass_id is not None else None
        for p in inp.classes
    ]
    subclasses = _lookup(club, Subclass, subclass_ids)
    resolved = []
    for class_id, level, subclass_id in zip(ids, levels, subclass_ids, strict=True):
        cls = _visible(classes[class_id], scope, edition, warnings)
        sub = _visible(subclasses.get(subclass_id), scope, edition, warnings)
        if cls is not None:
            resolved.append((cls, level, sub))
    if not resolved:
        raise PreviewError("Choose at least one available class.")
    if scope is Scope.PLAYER and len(resolved) > 1 and not multiclassing_enabled(club):
        warnings.append("Multiclassing is disabled. Only the first available class was kept.")
        return resolved[:1]
    return resolved


def _choice_rows(character, inp, resolved, candidates, scope, edition, warnings):
    club = character.club
    features = _lookup(club, OptionFeature, (p.feature_id for p in inp.choices))
    values = {
        kind: _lookup(
            club,
            model,
            (
                p.value
                for p in inp.choices
                if features[int(p.feature_id)].choice_kind == kind and p.value not in (None, "")
            ),
        )
        for kind, model in _VALUE_MODELS.items()
    }
    rows = {}
    for entry in inp.choices:
        feature = features[int(entry.feature_id)]
        slot = _integer(entry.slot, f"{feature.name} slot", minimum=0)
        kind = feature.choice_kind
        value = entry.value or None
        if kind in ("skill", "expertise") and not isinstance(value, str):
            warnings.append(f"{feature.name}: choose a skill. The pick was left out.")
            continue
        if kind in values and value is not None:
            value = values[kind][int(value)]
            if _visible(value, scope, edition, warnings) is None:
                continue
        if _visible(feature, scope, edition, warnings) is None:
            continue
        if kind == "subclass":
            warnings.append(f"{feature.name}: pick the subclass with its class.")
            continue
        if (feature.pk, slot) in rows:
            raise PreviewError(f"{feature.name}: a choice slot appears twice.")
        if not isinstance(entry.parts, dict) or any(
            not isinstance(key, str) for key in entry.parts
        ):
            raise PreviewError(f"{feature.name}: give parts by effect ID.")
        pick = CharacterChoice(character=character, feature=feature, slot=slot, parts=entry.parts)
        choices._set_value(pick, feature, value)
        rows[(feature.pk, slot)] = (pick, value)
    for index, (cls, level, subclass) in enumerate(resolved):
        if subclass is None:
            continue
        feature = next(
            (
                f
                for f in candidates
                if f.character_class_id == cls.pk
                and f.choice_kind == "subclass"
                and f.level <= level
                and f.choice_count
                and f.class_role in ("any", "first" if index == 0 else "added")
            ),
            None,
        )
        if feature is None:
            warnings.append(f"{subclass.name}: {cls.name} has no subclass choice at level {level}.")
        elif subclass.character_class_id != cls.pk:
            warnings.append(f"{subclass.name} is not a subclass of {cls.name} and was left out.")
        else:
            pick = CharacterChoice(character=character, feature=feature, slot=0, subclass=subclass)
            rows[(feature.pk, 0)] = (pick, subclass)
    return rows


def _validate_pick(character, state, pick, value, scope):
    feature = pick.feature
    kind = feature.choice_kind
    if scope is Scope.STAFF and value is not None:
        # Check staff picks using the usual slot and value rules with this value available.
        if kind == "subclass" and value.character_class_id == feature.character_class_id:
            state = replace(
                state, subclasses={**state.subclasses, feature.character_class_id: (value,)}
            )
        elif kind == "feat":
            state = replace(state, feats=(value,))
        elif kind == "option" and value.feature_id == feature.pk:
            active = tuple(
                _with_option(f, value) if f.pk == feature.pk else f for f in state.features
            )
            state = replace(state, features=active)
    choices.validate_pick(character, feature, pick.slot, value, build=state)


def _with_option(feature, option):
    candidate = copy(feature)
    candidate.active_options = (option,)
    return candidate


def _hp_rows(character, levels):
    return {
        (cls.pk, level): HitPointLevel(
            character=character,
            character_class=cls,
            class_level=level,
            method="fixed",
            die=cls.hit_die,
            value=hit_points.fixed_value(cls.hit_die),
        )
        for row in levels
        if (cls := row.character_class).hit_die
        for level in range(2 if row.is_first else 1, row.level + 1)
    }


def preview_state(club, inp, *, scope):
    """Return an unsaved character, its build snapshot and any input warnings."""
    warnings = []
    edition = inp.edition
    if edition not in EDITION_LABELS:
        raise PreviewError("Choose a rules edition.")
    if scope is Scope.PLAYER and edition and edition != club_edition(club):
        warnings.append(f"The club uses the {club_edition(club)} rules edition.")
        edition = club_edition(club)
    effective_edition = edition or club_edition(club)
    resolved = _resolved_classes(club, inp, scope, effective_edition, warnings)
    species = _lookup(club, Species, (inp.species_id,))
    backgrounds = _lookup(club, Background, (inp.background_id,))
    scores = _scores(club, inp, scope)
    levels = tuple(
        build.ClassLevel(cls, level, index == 0) for index, (cls, level, _) in enumerate(resolved)
    )
    first = levels[0].character_class
    character = Character(
        club=club,
        level=sum(row.level for row in levels),
        class_option=first,
        char_class=first.name,
        rules_edition=edition,
        ability_method=inp.ability_method,
        species_option=_visible(
            next(iter(species.values()), None), scope, effective_edition, warnings
        ),
        background_option=_visible(
            next(iter(backgrounds.values()), None), scope, effective_edition, warnings
        ),
        **scores,
    )
    catalog = build.load_catalog(
        club,
        effective_edition,
        character.species_option_id,
        character.background_option_id,
        [row.character_class.pk for row in levels],
    )
    rows = _choice_rows(
        character, inp, resolved, catalog.candidates, scope, effective_edition, warnings
    )
    hp = _hp_rows(character, levels)
    while True:
        state = build.assemble(
            character,
            levels,
            catalog.candidates,
            {key: pair[0] for key, pair in rows.items()},
            (),
            {},
            catalog.subclasses,
            catalog.feats,
            hp,
        )
        dropped = []
        for key, (pick, value) in rows.items():
            try:
                _validate_pick(character, state, pick, value, scope)
            except ValidationError as error:
                warnings.append(
                    f"{pick.feature.name}: {' '.join(error.messages)} The pick was left out."
                )
                dropped.append(key)
        if dropped:
            for key in dropped:
                del rows[key]
            continue
        changed = False
        for pick, value in rows.values():
            if not pick.parts:
                continue
            source = choices.effect_source(pick.feature, value)
            try:
                if source is None:
                    raise ValidationError("This choice has no parts.")
                numbers.validate_parts(character, source, pick.parts, build=state)
            except ValidationError as error:
                warnings.append(
                    f"{pick.feature.name}: {' '.join(error.messages)} The parts were left out."
                )
                pick.parts = {}
                changed = True
        if not changed:
            return character, state, warnings


def _number_row(number):
    return {
        "target": number.target,
        "key": number.key,
        "label": number.label,
        "total": number.total,
        "advantage": number.advantage,
        "base_kind": number.base_kind,
        "base": {key: getattr(number.base, key) for key in ("label", "amount", "detail")},
        "lines": [
            {
                key: getattr(line, key)
                for key in ("label", "amount", "detail", "counted", "advantage")
            }
            for line in number.effects
        ],
        "adjustment": {"amount": number.adjustment.amount, "note": number.adjustment.detail}
        if number.adjustment
        else None,
    }


def _feature_row(row, state, scores):
    worked = feature_numbers.for_row(row, state, scores=scores)
    parts_pick = state.parts_slots.get(row.feature.pk) if row.feature else None
    return {
        "feature_id": row.feature.pk if row.feature else None,
        "feat_id": row.feat.pk if row.feat else None,
        "name": row.name,
        "description": row.description,
        "level": row.level,
        "source_type": row.source_kind,
        "source_name": row.source_name,
        "uses_text": worked.uses_text,
        "level_values": worked.level_values,
        "picks": tuple(
            {
                "slot": p.slot,
                "value": _pick_value(p),
                "value_text": p.value_text(),
                "parts": p.parts or {},
            }
            for p in row.picks
        ),
        "parts": parts_pick.parts if parts_pick else {},
    }


def _pending_choice(character, state, slot):
    feature = slot.feature
    allowed = choices.allowed_values(character, feature, slot=slot.slot, build=state)
    return {
        "feature_id": feature.pk,
        "feature_name": feature.name,
        "slot": slot.slot,
        "choice_kind": feature.choice_kind,
        "allowed_count": len(allowed),
        "allowed_values": tuple({"value": a.key, "label": a.label} for a in allowed),
    }


def _pending_parts(character, state):
    rows = []
    for pending in build.pending_parts(character, build=state):
        if isinstance(pending.source, Feat):
            kind = "feat"
        elif isinstance(pending.source, FeatureOption):
            kind = "option"
        else:
            kind = "feature"
        rows.append(
            {
                "feature_id": pending.feature.pk,
                "feature_name": pending.feature.name,
                "slot": pending.slot,
                "source_type": kind,
                "source_id": pending.source.pk,
                "source_name": pending.source.name,
                "effect_ids": pending.effect_ids,
                "effects": tuple(
                    effects.describe(effect)
                    for effect in pending.source.effects
                    if effect.get("id") in pending.effect_ids
                ),
            }
        )
    return tuple(rows)


def _total(sheet, target, key=""):
    number = sheet.get((target, key))
    return number.total if number is not None else None


def _spellcasting(character, state, sheet):
    granted = {}
    for grant in grants.active_grants(character, state):
        granted.setdefault(grant.source_key, []).append(
            {
                "spell_id": grant.spell.pk,
                "name": grant.spell.name,
                "spell_level": grant.spell.level,
                "always_prepared": grant.always_prepared,
                "from": grant.from_name,
            }
        )
    sources = tuple(
        {
            "key": source.key,
            "label": source.label,
            "ability": source.ability,
            "caster_type": source.progression,
            "class_id": source.class_id,
            "list_class_id": source.list_class_id,
            "class_level": source.class_level,
            "granted": tuple(granted.get(source.key, ())),
            "spell_attack": _total(sheet, "spell_attack", source.key),
            "save_dc": _total(sheet, "spell_dc", source.key),
            "cantrips_known": _total(sheet, "cantrips_known", source.key),
            "spells_prepared": _total(sheet, "spells_prepared", source.key),
            "max_spell_level": casting.max_spell_level(source, build=state),
        }
        for source in casting.sources(character, build=state)
    )
    table = casting.slots(character, build=state)
    pact = None
    if table.pact is not None:
        pact = {
            "count": _total(sheet, "pact_slots") or 0,
            "level": table.pact[1],
            "working": table.pact_working,
        }
    return {
        "sources": sources,
        "slots": {
            "levels": {
                str(n): _total(sheet, "spell_slots", str(n)) or 0
                for n, count in enumerate(table.levels, 1)
                if count
            },
            "caster_level": table.caster_level,
            "working": table.working,
            "pact": pact,
        },
    }


def _hit_points(character, state):
    rows = None
    if state.levels and state.levels[0].is_first:
        rows = [
            ClassRow(cl.character_class, cl.character_class.name, cl.level, cl.is_first)
            for cl in state.levels
        ]
    levels = tuple(
        {
            "class_id": row.character_class.pk if row.character_class else None,
            "class_name": row.class_name,
            "class_level": row.class_level,
            "die": row.die,
            "method": row.method,
            "value": row.value,
            "pending": row.pending,
            "first_level": row.first_level,
            "fixed_value": hit_points.fixed_value(row.die),
        }
        for row in hit_points.levels(character, build=state, rows=rows)
    )
    return {"levels": levels}


def _proficiency_row(sheet, target, key, label, ability, sources, *, expertise=False):
    modifier = _total(sheet, target, key)
    return {
        "key": key,
        "label": label,
        "ability": ability,
        "proficient": bool(sources),
        "expertise": expertise,
        "modifier": modifier,
        "modifier_text": format_modifier(modifier),
        "sources": sources,
    }


def _sheet(character, state, worn, warnings):
    sheet = numbers.sheet_numbers(character, build=state, worn=worn)
    scores = {key: _total(sheet, "ability", key) for key in _SCORE_KEYS.values()}
    profs = build.proficiencies(character, build=state)
    classes = []
    for row in state.levels:
        cls = row.character_class
        sub = state.chosen_subclasses.get(cls.pk)
        classes.append(
            {
                "class_id": cls.pk,
                "class_name": cls.name,
                "level": row.level,
                "subclass_id": sub.pk if sub else None,
                "subclass_name": sub.name if sub else "",
            }
        )
    return PreviewSheet(
        total_level=state.total,
        proficiency_bonus=build.proficiency_bonus(state.total),
        class_levels=tuple(classes),
        abilities={
            "method": character.ability_method,
            "base": {key: getattr(character, key) for key in scores},
            "total": scores,
            "modifier": {
                key: (score - 10) // 2 if score is not None else None
                for key, score in scores.items()
            },
        },
        saves=tuple(
            _proficiency_row(sheet, "save", key, label, key, profs.saves.get(key, ()))
            for key, label in rules.SAVES
        ),
        skills=tuple(
            _proficiency_row(
                sheet,
                "skill",
                key,
                label,
                ability,
                prof.sources if (prof := profs.skills.get(key)) else (),
                expertise=bool(prof and prof.level == "expertise"),
            )
            for key, label, ability in rules.SKILLS
        ),
        tools=tuple(asdict(row) for row in build.tool_rows(character, build=state)),
        features=tuple(
            _feature_row(row, state, scores)
            for row in build.active_features(character, build=state)
        ),
        pending_choices=tuple(
            _pending_choice(character, state, slot)
            for slot in build.pending_choices(character, build=state)
        ),
        pending_parts=_pending_parts(character, state),
        sheet_numbers=tuple(_number_row(number) for number in sheet.values()),
        ac=_total(sheet, "ac"),
        max_hp=_total(sheet, "max_hp"),
        hit_points=_hit_points(character, state),
        spellcasting=_spellcasting(character, state, sheet),
        warnings=tuple(warnings),
    )


def sheet_from_state(character, state, warnings):
    """Work out the sheet of a preview state with fixed hit points and nothing worn."""
    return _sheet(character, state, Worn(method=CharacterAc.Method.WORKED), warnings)


def preview_sheet(club, inp, *, scope):
    """Work out a preview with fixed hit points and nothing worn."""
    with refuse_writes():
        character, state, warnings = preview_state(club, inp, scope=scope)
        return sheet_from_state(character, state, warnings)


def saved_sheet(character):
    """Assemble the same sheet data using the saved character's build and equipment."""
    state = build.load_build(character)
    return _sheet(character, state, worn_loader(character, state), ())
