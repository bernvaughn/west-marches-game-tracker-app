"""Compute a character's build: levels, active features, picks and proficiencies.

``load_build`` reads everything in a fixed number of queries. Every public function
takes the character and an optional ``build=`` snapshot, so a panel loads once and
passes it on. Rules, from the feature design:

* Class features show up to that class's level, and only when their class role fits:
  ``first`` for the first class, ``added`` for an added class, ``any`` for both.
  Subclass features show only after the
  subclass pick, and up to the class level. Species and background features show up to
  the character's total level. One row shows for each chosen feat.
* An archived feature never shows, and its picks stay stored but count for nothing.
  An archived subclass, feat or option still counts for an existing pick. It only
  leaves the list of values for new picks.
* A subclass choice shows only when its class has an active subclass for the edition,
  or when a subclass is already picked.
* A slot is pending when it has no pick and has something to pick.
* The build is memoised per GET request. Its dict fields are read-only.
"""

from dataclasses import dataclass, field
from types import MappingProxyType

from django.db.models import Exists, OuterRef, Prefetch, Q, prefetch_related_objects

from accounts.models import Club
from character_options import effects as effect_rules
from character_options import feature_numbers, rules
from character_options.editions import club_edition, edition_q
from character_options.models import Feat, FeatureOption, OptionFeature, Subclass
from core import request_memo
from player_characters.classes import class_rows
from player_characters.models import CharacterAddedClass
from player_characters.sheet import format_modifier
from spells.models import FeatureSpell

from .models import CharacterChoice, HitPointLevel, NumberAdjustment, ProficiencyMark

MARKED_BY_HAND = "Marked by hand"
SOURCE_ORDER = {"class": 0, "subclass": 1, "species": 2, "background": 3, "feat": 4}


@dataclass(frozen=True)
class ClassLevel:
    """One class and the levels the character has in it."""

    character_class: object
    level: int
    is_first: bool = False


def total_level(character):
    """Return the character's level. A blank level counts as level 1."""
    return character.level or 1


def proficiency_bonus(level):
    """Return the proficiency bonus for a level: +2 at level 1, +1 every 4 levels."""
    return 2 + (level - 1) // 4


def class_levels(character):
    """Return the character's class levels, first class first.

    Reads ``class_rows`` and keeps the rows with a listed class, so a custom first class
    has no row. A blank level counts as level 1. This is the only build code that reads
    class data.
    """
    return [
        ClassLevel(
            row.character_class,
            row.level if row.level is not None else total_level(character),
            row.is_first,
        )
        for row in class_rows(character)
        if row.character_class is not None
    ]


def _role_fits(role, is_first):
    """Return True when a feature's class role fits the class."""
    if role == "first":
        return is_first
    if role == "added":
        return not is_first
    return True


@dataclass(frozen=True)
class ChoiceSlot:
    """One slot of a feature's choice, with its pick if any."""

    feature: object
    slot: int
    pick: object
    pickable: bool
    count: int = 0

    @property
    def pending(self):
        """True when nothing is picked and the slot is shown.

        A feat slot stays pending when the club has no feat yet. A subclass choice
        is not shown at all while its class has no active subclass.
        """
        return self.pick is None and self.pickable


@dataclass(frozen=True)
class FeatureRow:
    """One line of the features panel."""

    feature: object
    feat: object
    source_kind: str
    source_name: str
    level: int
    name: str
    description: str
    picks: tuple = ()


@dataclass(frozen=True)
class BuildState:
    """A snapshot of everything the build functions read."""

    character: object
    levels: tuple
    total: int
    features: tuple
    slots: tuple
    picks: dict
    marks: tuple
    subclasses: dict
    feats: tuple
    chosen_subclasses: dict = field(default_factory=dict)
    adjustments: dict = field(default_factory=lambda: MappingProxyType({}))
    parts_slots: dict = field(default_factory=lambda: MappingProxyType({}))
    hp_entries: dict = field(default_factory=lambda: MappingProxyType({}))


def _source(feature):
    """Return (kind, source object) for a feature."""
    for kind, attr in (
        ("class", "character_class"),
        ("subclass", "subclass"),
        ("species", "species"),
        ("background", "background"),
    ):
        obj = getattr(feature, attr)
        if obj is not None:
            return kind, obj
    return "class", None


def _sort_key(feature):
    return (SOURCE_ORDER[_source(feature)[0]], feature.level, feature.sort_order, feature.name)


def _slot_pickable(feature, subclasses, feats):
    """Option slots with no active option are hidden. Other kinds stay pending."""
    if feature.choice_kind == "option":
        return bool(feature.active_options)
    return True


def _subclass_choice_shown(feature, subclasses, picks_by_slot):
    """A subclass choice shows only with a pick or an active subclass to pick."""
    if feature.choice_kind != "subclass":
        return True
    if subclasses.get(feature.character_class_id):
        return True
    pick = picks_by_slot.get((feature.pk, 0))
    return pick is not None and pick.subclass is not None


def load_build(character, *, hp=True, without_feature=None):
    """Return the character's build, loaded once per GET request.

    ``hp=False`` skips the hit point rows and is never memoised. A data migration uses it
    before the hit point table exists. ``without_feature`` is a feature pk: the build leaves
    out the saved picks of that feature, as if they were not made. It is never memoised.
    """
    if without_feature is not None:
        return _load_build(character, without_feature=without_feature)
    if character.pk is None or not hp:
        return _load_build(character, hp=hp)
    return request_memo.memo(_build_key(character), lambda: _load_build(character))


def _build_key(character):
    return (
        "load_build",
        character.pk,
        character.level,
        character.class_option_id,
        character.char_class,
        character.species_option_id,
        character.background_option_id,
        character.rules_edition,
    )


def _source_q(species_id, background_id, class_ids):
    """The Q that picks the features a character can have, or None when there is none."""
    parts = []
    if species_id:
        parts.append(Q(species_id=species_id))
    if background_id:
        parts.append(Q(background_id=background_id))
    if class_ids:
        parts.append(Q(character_class_id__in=class_ids))
        parts.append(Q(subclass__character_class_id__in=class_ids))
    source_q = parts.pop() if parts else None
    for part in parts:
        source_q |= part
    return source_q


def _feature_query(club, edition_filter, source_q, *, include_spell_grants=True):
    options = Prefetch(
        "options",
        queryset=FeatureOption.objects.filter(is_active=True),
        to_attr="active_options",
    )
    features = (
        OptionFeature.objects.for_club(club)
        .filter(edition_filter, source_q, is_active=True)
        .select_related("species", "character_class", "subclass", "background")
        .prefetch_related(options)
    )
    if include_spell_grants:
        features = features.annotate(
            has_spell_grants=Exists(FeatureSpell.objects.filter(feature_id=OuterRef("pk")))
        )
    return features


@dataclass(frozen=True)
class Catalog:
    candidates: tuple
    subclasses: dict
    feats: tuple


def load_catalog(
    club,
    edition,
    species_id,
    background_id,
    class_ids,
    *,
    include_archived=False,
    spell_grants=True,
):
    """Load active features and the subclasses and feats for the given sources.

    Archived features never count. Callers may opt into archived subclass and feat rows.
    """
    edition_filter = edition_q(edition)
    source_q = _source_q(species_id, background_id, class_ids)
    candidates = (
        tuple(_feature_query(club, edition_filter, source_q, include_spell_grants=spell_grants))
        if source_q
        else ()
    )
    visibility = {} if include_archived else {"is_active": True}
    subclasses = {}
    for sub in Subclass.objects.for_club(club).filter(
        edition_filter, character_class_id__in=class_ids, **visibility
    ):
        subclasses.setdefault(sub.character_class_id, []).append(sub)
    feats = tuple(Feat.objects.for_club(club).filter(edition_filter, **visibility))
    return Catalog(candidates, subclasses, feats)


def _load_build(character, *, hp=True, without_feature=None):
    """Load a snapshot of the character's build in about seven queries."""
    levels = tuple(class_levels(character))
    class_ids = [cl.character_class.pk for cl in levels]
    club = character.club
    catalog = load_catalog(
        club,
        character.rules_edition or club_edition(club),
        character.species_option_id,
        character.background_option_id,
        class_ids,
        spell_grants=hp,
    )
    picks_by_slot = {
        (p.feature_id, p.slot): p
        for p in CharacterChoice.objects.filter(character=character).select_related(
            "feat", "option", "subclass", "weapon"
        )
        if p.feature_id != without_feature
    }
    marks = tuple(ProficiencyMark.objects.filter(character=character))
    adjustments = {}
    if character.pk is not None:
        adjustments = {
            (a.target, a.key): a for a in NumberAdjustment.objects.filter(character=character)
        }
    hp_rows = {}
    if character.pk is not None and hp:
        hp_rows = {
            (r.character_class_id, r.class_level): r
            for r in HitPointLevel.objects.filter(character=character)
        }
    return assemble(
        character,
        levels,
        catalog.candidates,
        picks_by_slot,
        marks,
        adjustments,
        catalog.subclasses,
        catalog.feats,
        hp_rows,
    )


def choice_count_at(feature, level):
    """Return how many slots a feature's choice has at a level."""
    if feature.choice_count_kind != "table":
        return feature.choice_count
    row = feature_numbers.level_row(feature.level_table, level)
    if not row:
        return 0
    uses = rules.table_uses(row["values"][0])
    return uses if isinstance(uses, int) else 0


def assemble(
    character,
    levels,
    candidates,
    picks_by_slot,
    marks,
    adjustments,
    subclasses,
    feats,
    hp_rows=None,
):
    """Build the snapshot from loaded rows. No queries."""
    total = total_level(character)
    class_level = {cl.character_class.pk: cl.level for cl in levels}
    class_first = {cl.character_class.pk: cl.is_first for cl in levels}

    def slots_for(feature, level):
        if not feature.choice_kind or feature.choice_timing in ("use", "long_rest"):
            return []
        pickable = _slot_pickable(feature, subclasses, feats)
        count = choice_count_at(feature, level)
        return [
            ChoiceSlot(feature, n, picks_by_slot.get((feature.pk, n)), pickable, count)
            for n in range(count)
        ]

    def level_of(feature):
        if feature.character_class_id is not None:
            return class_level.get(feature.character_class_id, 0)
        if feature.subclass_id is not None:
            return class_level.get(chosen_ids.get(feature.subclass_id), 0)
        return total

    # Class features first: they hold the subclass pick.
    class_features = sorted(
        (
            f
            for f in candidates
            if f.character_class_id is not None
            and f.level <= class_level.get(f.character_class_id, 0)
            and _role_fits(f.class_role, class_first.get(f.character_class_id, False))
            and _subclass_choice_shown(f, subclasses, picks_by_slot)
        ),
        key=_sort_key,
    )
    chosen = {}
    for feature in class_features:
        if feature.choice_kind == "subclass":
            pick = picks_by_slot.get((feature.pk, 0))
            if pick is not None and pick.subclass is not None:
                chosen[feature.character_class_id] = pick.subclass

    chosen_ids = {sub.pk: cid for cid, sub in chosen.items()}
    active = list(class_features)
    for feature in candidates:
        if feature.character_class_id is not None:
            continue
        if feature.subclass_id is not None:
            cid = chosen_ids.get(feature.subclass_id)
            if cid is not None and feature.level <= class_level[cid]:
                active.append(feature)
        elif feature.level <= total:
            active.append(feature)
    active.sort(key=_sort_key)

    slots = tuple(slot for feature in active for slot in slots_for(feature, level_of(feature)))
    parts_slots = {
        feature.pk: picks_by_slot[(feature.pk, 0)]
        for feature in active
        if not feature.choice_kind and (feature.pk, 0) in picks_by_slot
    }
    return BuildState(
        character=character,
        levels=levels,
        total=total,
        features=tuple(active),
        slots=slots,
        picks=MappingProxyType(picks_by_slot),
        marks=marks,
        subclasses=MappingProxyType({cid: tuple(subs) for cid, subs in subclasses.items()}),
        feats=feats,
        chosen_subclasses=MappingProxyType(chosen),
        adjustments=MappingProxyType(adjustments),
        parts_slots=MappingProxyType(parts_slots),
        hp_entries=MappingProxyType(hp_rows or {}),
    )


def preload_builds(characters):
    """Seed the request memo with the builds of many characters in a fixed query count.

    Does nothing outside a request memo. Each seeded build equals ``_load_build``.
    """
    if not request_memo.is_active():
        return
    chars = [c for c in characters if c.pk is not None]
    if not chars:
        return
    prefetch_related_objects(
        chars,
        "class_option",
        Prefetch(
            "added_classes",
            queryset=CharacterAddedClass.objects.select_related("character_class"),
        ),
    )
    clubs = Club.objects.in_bulk({c.club_id for c in chars})
    picks = {}
    for pick in CharacterChoice.objects.filter(character__in=chars).select_related(
        "feat", "option", "subclass", "weapon"
    ):
        picks.setdefault(pick.character_id, {})[(pick.feature_id, pick.slot)] = pick
    marks = {}
    for mark in ProficiencyMark.objects.filter(character__in=chars):
        marks.setdefault(mark.character_id, []).append(mark)
    adjustments = {}
    for adj in NumberAdjustment.objects.filter(character__in=chars):
        adjustments.setdefault(adj.character_id, {})[(adj.target, adj.key)] = adj
    hp_rows = {}
    for row in HitPointLevel.objects.filter(character__in=chars):
        hp_rows.setdefault(row.character_id, {})[(row.character_class_id, row.class_level)] = row

    groups = {}
    for character in chars:
        club = clubs[character.club_id]
        edition = character.rules_edition or club_edition(club)
        groups.setdefault((club.pk, edition), []).append(character)
    for (club_id, edition), members in groups.items():
        club = clubs[club_id]
        edition_filter = edition_q(edition)
        levels_of = {c.pk: tuple(class_levels(c)) for c in members}
        all_class_ids = {cl.character_class.pk for lv in levels_of.values() for cl in lv}
        source_qs = [
            _source_q(
                c.species_option_id,
                c.background_option_id,
                [cl.character_class.pk for cl in levels_of[c.pk]],
            )
            for c in members
        ]
        source_qs = [q for q in source_qs if q is not None]
        union = source_qs.pop() if source_qs else None
        for q in source_qs:
            union |= q
        group_features = []
        if union is not None:
            group_features = list(_feature_query(club, edition_filter, union))
        group_subs = {}
        if all_class_ids:
            for sub in Subclass.objects.for_club(club).filter(
                edition_filter, character_class_id__in=all_class_ids, is_active=True
            ):
                group_subs.setdefault(sub.character_class_id, []).append(sub)
        group_feats = tuple(Feat.objects.for_club(club).filter(edition_filter, is_active=True))
        for character in members:
            levels = levels_of[character.pk]
            class_ids = {cl.character_class.pk for cl in levels}
            candidates = [
                f
                for f in group_features
                if f.species_id == character.species_option_id
                and f.species_id is not None
                or f.background_id == character.background_option_id
                and f.background_id is not None
                or f.character_class_id in class_ids
                or (f.subclass_id is not None and f.subclass.character_class_id in class_ids)
            ]
            subclasses = {
                cid: list(group_subs.get(cid, ())) for cid in class_ids if group_subs.get(cid)
            }
            state = assemble(
                character,
                levels,
                candidates,
                picks.get(character.pk, {}),
                tuple(marks.get(character.pk, ())),
                adjustments.get(character.pk, {}),
                subclasses,
                group_feats,
                hp_rows.get(character.pk, {}),
            )
            request_memo.memo(_build_key(character), lambda state=state: state)


def hp_entries(character, *, build=None):
    """Return {(class pk, class level): HitPointLevel} for the character."""
    return _state(character, build).hp_entries


def _state(character, build):
    return build if build is not None else load_build(character)


def chosen_subclass(character, character_class, *, build=None):
    """Return the subclass picked for a class, or None.

    Only a pick on an active subclass feature of that class counts, and only once the
    character has the feature's level in the class. An archived subclass still counts.
    """
    state = _state(character, build)
    return state.chosen_subclasses.get(getattr(character_class, "pk", character_class))


def _active_picks(state):
    return [(s.feature, s.pick) for s in state.slots if s.pick is not None]


def chosen_feats(character, *, build=None):
    """Return the feats picked in active feat slots, in pick order."""
    state = _state(character, build)
    return [
        (feature, pick.feat)
        for feature, pick in _active_picks(state)
        if feature.choice_kind == "feat" and pick.feat is not None
    ]


def active_features(character, *, build=None):
    """Return the feature rows the character has now.

    Class features up to the class level; subclass features after the pick and up to
    the class level; species and background features up to the total level; one row per
    chosen feat. Archived features never show. Order: class, subclass, species,
    background, feat, then level, sort order and name.
    """
    state = _state(character, build)
    picks_of = {}
    for slot in state.slots:
        if slot.pick is not None:
            picks_of.setdefault(slot.feature.pk, []).append(slot.pick)
    rows = []
    for feature in state.features:
        kind, source = _source(feature)
        rows.append(
            FeatureRow(
                feature=feature,
                feat=None,
                source_kind=kind,
                source_name=source.name if source else "",
                level=feature.level,
                name=feature.name,
                description=feature.description,
                picks=tuple(picks_of.get(feature.pk, ())),
            )
        )
    feat_rows = [
        FeatureRow(
            feature=None,
            feat=feat,
            source_kind="feat",
            source_name=feature.name,
            level=feature.level,
            name=feat.name,
            description=feat.description,
        )
        for feature, feat in chosen_feats(character, build=state)
    ]
    feat_rows.sort(key=lambda r: (r.level, r.name))
    return rows + feat_rows


def choice_slots(character, *, build=None):
    """Return a slot for each choice on each active feature."""
    return list(_state(character, build).slots)


def pending_choices(character, *, build=None):
    """Return the slots with nothing picked that have something to pick."""
    return [s for s in _state(character, build).slots if s.pending]


@dataclass(frozen=True)
class SkillProficiency:
    level: str
    sources: tuple


@dataclass(frozen=True)
class Proficiencies:
    skills: dict
    saves: dict
    tools: dict


def proficiencies(character, *, build=None):
    """Return skill, save and tool proficiencies with their sources.

    Sources: grants of active features, skill picks (proficient), expertise picks
    (expertise) and marks. Expertise wins over proficient. Unknown keys are skipped.
    """
    state = _state(character, build)
    skills = {}
    saves = {}
    tools = {}

    def add_skill(key, level, source):
        if key not in rules.SKILL_KEYS:
            return
        old_level, sources = skills.get(key, ("proficient", []))
        if level == "expertise":
            old_level = "expertise"
        if source not in sources:
            sources.append(source)
        skills[key] = (old_level, sources)

    def add_save(key, source):
        if key in rules.SAVE_KEYS:
            sources = saves.setdefault(key, [])
            if source not in sources:
                sources.append(source)

    for feature in state.features:
        for key in feature.grants_skills or ():
            add_skill(key, "proficient", feature.name)
        for key in feature.grants_saves or ():
            add_save(key, feature.name)
        for key in feature.grants_tools or ():
            if key in rules.TOOL_KEYS:
                tools.setdefault(key, {}).setdefault(feature.name, None)
    for feature, pick in _active_picks(state):
        if pick.skill and feature.choice_kind in ("skill", "skill_tool"):
            add_skill(pick.skill, "proficient", feature.name)
        if pick.skill and feature.choice_kind in ("tool", "skill_tool"):
            if pick.skill in rules.TOOL_KEYS:
                tools.setdefault(pick.skill, {}).setdefault(feature.name, None)
        elif pick.skill and feature.choice_kind == "expertise":
            add_skill(pick.skill, "expertise", feature.name)
    for obj, parts in _effect_sources(state):
        for effect in obj.effects:
            _add_proficiency_effect(effect, parts, obj.name, add_skill, add_save)
    for mark in state.marks:
        if mark.kind == ProficiencyMark.Kind.SKILL:
            add_skill(mark.key, mark.level, MARKED_BY_HAND)
        else:
            add_save(mark.key, MARKED_BY_HAND)
    for obj, parts in _effect_sources(state):
        for effect in obj.effects:
            if (
                effect.get("amount") == "proficient_or_expertise"
                and effect.get("target") == "skill"
            ):
                for key in _skill_keys(effect, parts):
                    level = "expertise" if key in skills else "proficient"
                    add_skill(key, level, obj.name)
    return Proficiencies(
        skills={k: SkillProficiency(lvl, tuple(src)) for k, (lvl, src) in skills.items()},
        saves={k: tuple(v) for k, v in saves.items()},
        tools={key: tuple(sources) for key, sources in tools.items()},
    )


def _effect_sources(state):
    """Return (object with effects, parts) for granted features, then picked feats and options."""
    found = []
    for feature in state.features:
        row = state.parts_slots.get(feature.pk)
        if feature.effects:
            found.append((feature, row.parts if row is not None else {}))
    for feature, pick in _active_picks(state):
        obj = pick.feat if feature.choice_kind == "feat" else pick.option
        if obj is not None and obj.effects:
            found.append((obj, pick.parts))
    return found


def _skill_keys(effect, parts):
    """Return the keys an effect names: one key, the player's choice, or every skill."""
    key = effect.get("key")
    if key == effect_rules.CHOICE:
        return effect_rules.chosen_keys(effect, parts) or []
    if key == effect_rules.ALL_SKILLS and effect.get("target") == "skill":
        return [skill_key for skill_key, _label, _ability in rules.SKILLS]
    return [key]


def _add_proficiency_effect(effect, parts, name, add_skill, add_save):
    """Add the proficiency or expertise an effect grants. Other effects add nothing here."""
    amount = effect.get("amount")
    if effect.get("with_save") is True:
        for one in _skill_keys(effect, parts):
            add_save(one, name)
    if amount not in ("proficient", "expertise"):
        return
    for one in _skill_keys(effect, parts):
        if effect.get("target") == "skill":
            add_skill(one, "expertise" if amount == "expertise" else "proficient", name)
        elif effect.get("target") == "save" and amount == "proficient":
            add_save(one, name)


@dataclass(frozen=True)
class PendingParts:
    """A pick or granted feature whose choice effects have no valid parts yet."""

    feature: object
    slot: int
    source: object
    effect_ids: tuple


def pending_parts(character, *, build=None):
    """Return the choices whose parts are missing, for effects that would count.

    A choice on a hand-entered number is not pending for a granted feature or an
    older pick, because it would add nothing.
    """
    from character_build import numbers

    state = _state(character, build)
    return [
        PendingParts(feature, slot, source, ids)
        for source, feature, slot, ids in numbers.pending_sources(state)
    ]


@dataclass(frozen=True)
class SaveRow:
    key: str
    label: str
    ability: str
    score: object
    proficient: bool
    modifier: object
    modifier_text: str
    sources: tuple


@dataclass(frozen=True)
class SkillRow:
    key: str
    label: str
    ability: str
    proficient: bool
    expertise: bool
    modifier: object
    modifier_text: str
    sources: tuple


def save_rows(character, *, build=None):
    """Return the six saving throw rows. A blank score gives a dash."""
    state = _state(character, build)
    profs = proficiencies(character, build=state)
    from character_build import numbers

    worked = numbers.sheet_numbers(character, build=state)
    rows = []
    for key, label in rules.SAVES:
        score = worked[("ability", key)].total
        proficient = key in profs.saves
        mod = worked[("save", key)].total
        rows.append(
            SaveRow(
                key,
                label,
                key,
                score,
                proficient,
                mod,
                format_modifier(mod),
                profs.saves.get(key, ()),
            )
        )
    return rows


def skill_rows(character, *, build=None):
    """Return the 18 skill rows, worked from the sheet numbers."""
    state = _state(character, build)
    profs = proficiencies(character, build=state)
    from character_build import numbers

    worked = numbers.sheet_numbers(character, build=state)
    rows = []
    for key, label, ability in rules.SKILLS:
        prof = profs.skills.get(key)
        expertise = prof is not None and prof.level == "expertise"
        mod = worked[("skill", key)].total
        rows.append(
            SkillRow(
                key,
                label,
                ability,
                prof is not None,
                expertise,
                mod,
                format_modifier(mod),
                prof.sources if prof else (),
            )
        )
    return rows


@dataclass(frozen=True)
class ToolRow:
    key: str
    label: str
    sources: tuple


def tool_rows(character, *, build=None):
    """Return granted tool proficiencies in rules order."""
    tools = proficiencies(character, build=build).tools
    return [ToolRow(key, label, tools[key]) for key, label in rules.TOOLS if key in tools]


@dataclass(frozen=True)
class ResistanceRow:
    key: str
    label: str
    sources: tuple[str, ...]


def resistance_rows(character, *, build=None):
    """Return damage resistances and their distinct source names in rules order."""
    from character_build import numbers

    state = _state(character, build)
    by_key: dict[str, dict[str, None]] = {}
    for source, effect, key in numbers.target_effects(state, "resistance"):
        if key is None:
            continue
        keys = [key]
        if effect.get("key") == effect_rules.CHOICE:
            keys = effect_rules.chosen_keys(effect, source.parts) or []
        name = source.obj.name
        if isinstance(source.obj, FeatureOption):
            name = f"{source.feature.name}: {name}"
        for damage_type in keys:
            by_key.setdefault(damage_type, {})[name] = None
    return [
        ResistanceRow(key, label, tuple(by_key[key]))
        for key, label in rules.DAMAGE_TYPES
        if key in by_key
    ]


__all__ = [
    "BuildState",
    "Catalog",
    "ChoiceSlot",
    "ClassLevel",
    "FeatureRow",
    "PendingParts",
    "Proficiencies",
    "ResistanceRow",
    "SaveRow",
    "SkillProficiency",
    "SkillRow",
    "ToolRow",
    "active_features",
    "assemble",
    "choice_slots",
    "chosen_feats",
    "chosen_subclass",
    "class_levels",
    "load_build",
    "load_catalog",
    "pending_choices",
    "pending_parts",
    "preload_builds",
    "proficiencies",
    "proficiency_bonus",
    "resistance_rows",
    "save_rows",
    "skill_rows",
    "tool_rows",
    "total_level",
]
