"""Move a stored Perception bonus into the passive Perception adjustment line.

Passive Perception is worked out from the Perception skill. A bonus that a person typed
by hand and that the worked value lacks becomes an adjustment, so no displayed number moves.

This file holds its own frozen copy of the rules it needs. It imports only ``django`` and
the standard library and reads every model with ``apps.get_model``. A live model selects
every column it has today, and a later migration adds columns that do not exist yet when
this one runs. Do not import app code here, and do not "tidy" the copy to follow the app.

The copy works out only what passive Perception reads: the six ability scores, the
Perception skill and passive Perception. Sources: ``character_build/numbers.py``
(``_sources``, ``_gather``, ``_amount``, ``_line``, ``_worked``), ``character_build/build.py``
(``_assemble``, ``proficiencies``), ``player_characters/classes.py`` (``class_rows``),
``character_ac/worn.py`` and ``character_build/adjustments.py``.
"""

from collections import namedtuple

from django.db import migrations, transaction
from django.db.models import Q, Sum
from django.utils import timezone

NOTE = "Perception bonus entered by hand"
TARGET = "passive_perception"
ADJUSTMENT_MAX = 99
CHOICE = "choice"
DEFAULT_EDITION = "2024"
HAND = "hand"
COMPUTED = "computed"
ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
SKILLS = (
    "acrobatics",
    "animal_handling",
    "arcana",
    "athletics",
    "deception",
    "history",
    "insight",
    "intimidation",
    "investigation",
    "medicine",
    "nature",
    "perception",
    "performance",
    "persuasion",
    "religion",
    "sleight_of_hand",
    "stealth",
    "survival",
)
# The keys of each target that this copy reads. A choice effect picks from these.
TARGET_KEYS = {
    "ability": frozenset(ABILITIES),
    "skill": frozenset(SKILLS),
    TARGET: frozenset(),
}
PROFICIENCY_AMOUNTS = frozenset({"proficient", "expertise"})
SOURCE_ORDER = {"class": 0, "subclass": 1, "species": 2, "background": 3}

Source = namedtuple("Source", "obj parts class_id counts_on_hand")
Worn = namedtuple("Worn", "armor shield")
Build = namedtuple(
    "Build", "character total levels sources features picks marks adjustments"
)


def ability_modifier(score):
    """D&D modifier for a score, or None when the score is blank."""
    if score is None:
        return None
    return (score - 10) // 2


def proficiency_bonus(level):
    """Proficiency bonus for a level: +2 at level 1, +1 every 4 levels."""
    return 2 + (level - 1) // 4


def chosen_keys(effect, parts):
    """Return the keys a player chose for a choice effect, or None when they do not fit."""
    allowed_keys = TARGET_KEYS.get(effect.get("target"))
    choose = effect.get("choose")
    if allowed_keys is None or not isinstance(choose, dict):
        return None
    picked = (parts or {}).get(effect.get("id"))
    if not isinstance(picked, list) or len(picked) != choose.get("count"):
        return None
    allowed = set(choose.get("from") or allowed_keys)
    same_max = choose.get("same_max", 1)
    for key in picked:
        if not isinstance(key, str) or key not in allowed or picked.count(key) > same_max:
            return None
    return list(picked)


def condition_holds(condition, worn):
    """Return True or False for a condition, or None when the worn state is unknown."""
    if condition == "always":
        return True
    if worn is None:
        return None
    return {
        "armor": worn.armor,
        "no_armor": not worn.armor,
        "no_shield": not worn.shield,
        "no_armor_no_shield": not worn.armor and not worn.shield,
    }[condition]


def _total_level(character):
    return character.level or 1


def _class_levels(apps, character):
    """Return (class pk, level, is_first) for each listed class, first class first.

    The first class level is ``level`` minus the added levels. A custom first class has
    no row. A blank level counts as level 1.
    """
    if not (character.char_class or character.class_option_id is not None):
        return []
    Added = apps.get_model("player_characters", "CharacterAddedClass")
    added = list(Added.objects.filter(character=character).order_by("position", "id"))
    rows = []
    if character.class_option_id is not None:
        first = None
        if character.level is not None:
            first = character.level - sum(a.levels for a in added)
        rows.append((character.class_option_id, first, True))
    rows.extend((a.character_class_id, a.levels, False) for a in added)
    total = _total_level(character)
    return [(pk, level if level is not None else total, first) for pk, level, first in rows]


def _role_fits(role, is_first):
    if role == "first":
        return is_first
    if role == "added":
        return not is_first
    return True


def _feature_kind(feature):
    for kind, attr in (
        ("class", "character_class_id"),
        ("subclass", "subclass_id"),
        ("species", "species_id"),
        ("background", "background_id"),
    ):
        if getattr(feature, attr) is not None:
            return kind
    return "class"


def _sort_key(feature):
    return (SOURCE_ORDER[_feature_kind(feature)], feature.level, feature.sort_order, feature.name)


def _feature_class_id(feature):
    if feature.character_class_id is not None:
        return feature.character_class_id
    if feature.subclass_id is not None:
        return feature.subclass.character_class_id
    return None


def _load(apps, character):
    """Load what passive Perception reads: the active features, picks, marks and adjustments."""
    OptionFeature = apps.get_model("character_options", "OptionFeature")
    Subclass = apps.get_model("character_options", "Subclass")
    CharacterChoice = apps.get_model("character_build", "CharacterChoice")
    ProficiencyMark = apps.get_model("character_build", "ProficiencyMark")
    NumberAdjustment = apps.get_model("character_build", "NumberAdjustment")

    levels = _class_levels(apps, character)
    class_ids = [pk for pk, _level, _first in levels]
    total = _total_level(character)
    club = character.club
    edition = getattr(character, "rules_edition", "") or getattr(club, "rules_edition", "")
    edition = edition or DEFAULT_EDITION
    edition_filter = Q(edition="") | Q(edition=edition)

    parts = []
    if character.species_option_id:
        parts.append(Q(species_id=character.species_option_id))
    if character.background_option_id:
        parts.append(Q(background_id=character.background_option_id))
    if class_ids:
        parts.append(Q(character_class_id__in=class_ids))
        parts.append(Q(subclass__character_class_id__in=class_ids))
    source_q = parts.pop() if parts else None
    for part in parts:
        source_q |= part
    candidates = []
    if source_q is not None:
        candidates = list(
            OptionFeature.objects.filter(club=club)
            .filter(edition_filter, source_q, is_active=True)
            .select_related("subclass")
        )
    picks = {
        (p.feature_id, p.slot): p
        for p in CharacterChoice.objects.filter(character=character).select_related(
            "feat", "option"
        )
    }
    marks = list(ProficiencyMark.objects.filter(character=character))
    adjustments = {
        (a.target, a.key): a for a in NumberAdjustment.objects.filter(character=character)
    }
    subclasses = set()
    if class_ids:
        subclasses = set(
            Subclass.objects.filter(club=club)
            .filter(edition_filter, character_class_id__in=class_ids, is_active=True)
            .values_list("character_class_id", flat=True)
        )

    class_level = {pk: level for pk, level, _first in levels}
    class_first = {pk: first for pk, _level, first in levels}

    def subclass_choice_shown(feature):
        if feature.choice_kind != "subclass":
            return True
        if feature.character_class_id in subclasses:
            return True
        pick = picks.get((feature.pk, 0))
        return pick is not None and pick.subclass_id is not None

    class_features = sorted(
        (
            f
            for f in candidates
            if f.character_class_id is not None
            and f.level <= class_level.get(f.character_class_id, 0)
            and _role_fits(f.class_role, class_first.get(f.character_class_id, False))
            and subclass_choice_shown(f)
        ),
        key=_sort_key,
    )
    chosen = {}
    for feature in class_features:
        if feature.choice_kind == "subclass":
            pick = picks.get((feature.pk, 0))
            if pick is not None and pick.subclass_id is not None:
                chosen[feature.character_class_id] = pick.subclass_id
    chosen_ids = {sub_id: cid for cid, sub_id in chosen.items()}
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

    picked = []
    for feature in active:
        if not feature.choice_kind:
            continue
        for slot in range(feature.choice_count):
            pick = picks.get((feature.pk, slot))
            if pick is not None:
                picked.append((feature, pick))
    sources = []
    for feature in active:
        row = picks.get((feature.pk, 0)) if not feature.choice_kind else None
        if feature.effects:
            sources.append(
                Source(feature, (row.parts if row is not None else None) or {},
                       _feature_class_id(feature), False)
            )
    for feature, pick in picked:
        obj = pick.feat if feature.choice_kind == "feat" else pick.option
        if obj is not None and obj.effects:
            sources.append(
                Source(
                    obj,
                    pick.parts or {},
                    _feature_class_id(feature),
                    not pick.pre_automation,
                )
            )
    return Build(character, total, levels, sources, active, picked, marks, adjustments)


def _perception_level(build):
    """Return "expertise", "proficient" or None for the Perception skill."""
    level = None

    def add(new):
        nonlocal level
        if new == "expertise" or level is None:
            level = new

    for feature in build.features:
        if "perception" in (feature.grants_skills or ()):
            add("proficient")
    for feature, pick in build.picks:
        if pick.skill == "perception" and feature.choice_kind == "skill":
            add("proficient")
        elif pick.skill == "perception" and feature.choice_kind == "expertise":
            add("expertise")
    for source in build.sources:
        for effect in source.obj.effects:
            amount = effect.get("amount")
            if amount not in PROFICIENCY_AMOUNTS or effect.get("target") != "skill":
                continue
            key = effect.get("key")
            keys = [key]
            if key == CHOICE:
                keys = chosen_keys(effect, source.parts) or []
            if "perception" in keys:
                add("expertise" if amount == "expertise" else "proficient")
    for mark in build.marks:
        if mark.kind == "skill" and mark.key == "perception":
            add(mark.level)
    return level


def _expand(effect, parts):
    """Return (key, multiple) pairs of an effect, or None when a choice has no valid parts."""
    if effect.get("key") != CHOICE:
        return [(effect.get("key", ""), 1)]
    keys = chosen_keys(effect, parts)
    if keys is None:
        return None
    return [(key, keys.count(key)) for key in dict.fromkeys(keys)]


def _gather(build):
    """Return {(target, key): [(source, effect, multiple)]} for the targets this copy reads."""
    gathered = {}
    for source in build.sources:
        for effect in source.obj.effects:
            if effect.get("target") not in TARGET_KEYS:
                continue
            if effect.get("amount") in PROFICIENCY_AMOUNTS:
                continue
            for key, multiple in _expand(effect, source.parts) or ():
                gathered.setdefault((effect["target"], key), []).append((source, effect, multiple))
    return gathered


def _level_in(build, class_id):
    for pk, level, _first in build.levels:
        if pk == class_id:
            return level
    return build.total


def _amount(build, modifiers, source, effect, multiple):
    """Return an effect's amount, or None when a blank score blocks it."""
    amount = effect["amount"]
    value = effect.get("value", 0)
    if amount == "fixed":
        return value * multiple
    if amount == "per_level":
        return value * build.total * multiple
    if amount == "per_class_level":
        level = build.total if source.class_id is None else _level_in(build, source.class_id)
        return value * level * multiple
    if amount == "proficiency":
        return proficiency_bonus(build.total) * multiple
    if amount == "ability_mod":
        mod = modifiers.get(effect.get("ability"))
        return None if mod is None else mod * multiple
    return None


def _worked(build, worn, modifiers, gathered, target, key, base, kind):
    """Return the total of one number: base, then effects, then the adjustment."""
    total = base
    for source, effect, multiple in gathered.get((target, key), ()):
        if effect["amount"] == "advantage":
            continue
        condition = effect.get("condition", "always")
        if condition != "always" and condition_holds(condition, worn) is not True:
            continue
        if kind == HAND and not source.counts_on_hand:
            continue
        amount = _amount(build, modifiers, source, effect, multiple)
        cap = effect.get("cap")
        if cap and total is not None and amount is not None and amount > 0:
            amount = max(0, min(amount, cap - total))
        total = None if total is None or amount is None else total + amount
    row = build.adjustments.get((target, key))
    if row is not None and total is not None:
        total += row.amount
    return total


def _passive_perception(build, worn, hand_base=None):
    """Return the passive Perception total, or None when it cannot be worked out.

    ``hand_base`` is a hand-entered base. Then only effects of newer picks add to it.
    """
    gathered = _gather(build)
    character = build.character
    base_scores = {key: getattr(character, key) for key in ABILITIES}
    base_mods = {key: ability_modifier(score) for key, score in base_scores.items()}
    ability_kind = HAND if not getattr(character, "ability_method", "") else COMPUTED
    scores = {
        key: _worked(build, worn, base_mods, gathered, "ability", key, base_scores[key], ability_kind)
        for key in ABILITIES
    }
    modifiers = {key: ability_modifier(score) for key, score in scores.items()}
    bonus = proficiency_bonus(build.total)
    skill = None
    if modifiers["wisdom"] is not None:
        level = _perception_level(build)
        factor = 2 if level == "expertise" else 1 if level else 0
        skill = modifiers["wisdom"] + factor * bonus
    skill = _worked(build, worn, modifiers, gathered, "skill", "perception", skill, COMPUTED)
    if hand_base is not None:
        return _worked(build, worn, modifiers, gathered, TARGET, "", hand_base, HAND)
    base = None if skill is None else 10 + skill
    return _worked(build, worn, modifiers, gathered, TARGET, "", base, COMPUTED)


def _load_worn(apps, character):
    """Return the worn state when the character works AC out, else None."""
    CharacterAc = apps.get_model("character_ac", "CharacterAc")
    row = CharacterAc.objects.filter(character=character).first()
    if row is None or row.method != "worked":
        return None
    WornItem = apps.get_model("character_ac", "WornItem")
    LedgerLine = apps.get_model("ledger", "LedgerLine")
    totals = (
        LedgerLine.objects.filter(entry__character=character, item__isnull=False)
        .values("item_id")
        .annotate(total=Sum("quantity"))
    )
    held = {r["item_id"] for r in totals if r["total"] and r["total"] >= 1}
    roles = {m.role for m in WornItem.objects.filter(character=character) if m.item_id in held}
    return Worn(armor="armor" in roles, shield="shield" in roles)


def _set_adjustment(apps, character, amount):
    NumberAdjustment = apps.get_model("character_build", "NumberAdjustment")
    Change = apps.get_model("character_build", "NumberAdjustmentChange")
    with transaction.atomic():
        row = (
            NumberAdjustment.objects.select_for_update()
            .filter(character=character, target=TARGET, key="")
            .first()
        )
        old_amount = row.amount if row is not None else None
        if row is None:
            row = NumberAdjustment(character=character, target=TARGET, key="")
        elif (row.amount, row.note) == (amount, NOTE):
            return
        row.amount, row.note, row.by, row.at = amount, NOTE, None, timezone.now()
        row.save()
        Change.objects.create(
            character=character,
            target=TARGET,
            key="",
            action="set" if old_amount is None else "changed",
            old_amount=old_amount,
            new_amount=amount,
            note=NOTE,
            by=None,
        )


def _clear_adjustment(apps, character):
    NumberAdjustment = apps.get_model("character_build", "NumberAdjustment")
    Change = apps.get_model("character_build", "NumberAdjustmentChange")
    with transaction.atomic():
        row = (
            NumberAdjustment.objects.select_for_update()
            .filter(character=character, target=TARGET, key="")
            .first()
        )
        if row is None:
            return
        Change.objects.create(
            character=character,
            target=TARGET,
            key="",
            action="cleared",
            old_amount=row.amount,
            note=row.note,
            by=None,
        )
        row.delete()


def _numbers(apps, character):
    """Return (build, worn, worked total) for a character."""
    build = _load(apps, character)
    worn = _load_worn(apps, character)
    return build, worn, _passive_perception(build, worn)


def move_stored_bonus(apps, character):
    """Return the delta written to the passive Perception adjustment, or None.

    None means nothing was moved: the bonus is blank, the worked number is blank, or the
    new adjustment is out of range. 0 means the worked value already matches, or the bonus
    was moved before.
    """
    if character.perception_bonus is None:
        return None
    Change = apps.get_model("character_build", "NumberAdjustmentChange")
    if Change.objects.filter(character=character, target=TARGET, key="", note=NOTE).exists():
        return 0
    build, worn, new = _numbers(apps, character)
    if new is None:
        return None
    old = _passive_perception(build, worn, hand_base=10 + character.perception_bonus)
    delta = old - new
    if delta == 0:
        return 0
    row = build.adjustments.get((TARGET, ""))
    amount = (row.amount if row is not None else 0) + delta
    if amount == 0:
        _clear_adjustment(apps, character)
    elif abs(amount) > ADJUSTMENT_MAX:
        return None
    else:
        _set_adjustment(apps, character, amount)
    return delta


def move_all(apps):
    """Move the stored bonus of every character that has one. Return the counts."""
    Character = apps.get_model("player_characters", "Character")
    counts = {"moved": 0, "unchanged": 0, "skipped_blank": 0, "skipped_range": 0}
    characters = (
        Character.objects.filter(perception_bonus__isnull=False)
        .select_related("club")
        .order_by("pk")
    )
    for character in characters:
        delta = move_stored_bonus(apps, character)
        if delta is None:
            blank = _numbers(apps, character)[2] is None
            counts["skipped_blank" if blank else "skipped_range"] += 1
        elif delta == 0:
            counts["unchanged"] += 1
        else:
            counts["moved"] += 1
    return counts


def forwards(apps, schema_editor):
    Character = apps.get_model("player_characters", "Character")
    if not Character.objects.filter(perception_bonus__isnull=False).exists():
        return
    move_all(apps)


class Migration(migrations.Migration):
    dependencies = [
        ("character_build", "0003_parts_and_adjustments"),
        ("player_characters", "0025_character_portrait"),
        ("character_options", "0012_srd_edited"),
        ("character_options", "0013_characterclass_hit_die"),
        ("player_characters", "0026_character_ability_method"),
        ("character_ac", "0001_initial"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
