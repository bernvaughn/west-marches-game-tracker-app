"""Allowed values, validation and writes for character picks, plus who may pick."""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import Truncator

from accounts.permissions import membership_in
from character_options import effects as effect_rules
from character_options import rules
from items import weapons
from items.models import Item
from player_characters import life

from . import numbers
from .build import load_build, pending_choices, pending_parts, proficiencies
from .models import CharacterChoice, CharacterChoiceChange, DeferredChoice


@dataclass(frozen=True)
class AllowedValue:
    """A value a slot accepts. ``key`` is a skill key or a pk as text."""

    key: str
    label: str
    value: object


def _other_skill_picks(state, feature, slot, kinds):
    return {
        s.pick.skill
        for s in state.slots
        if s.pick is not None
        and s.pick.skill
        and s.feature.choice_kind in kinds
        and (s.feature.pk, s.slot) != (feature.pk, slot)
    }


def _proficient_skills(state, feature, slot):
    """Skills from grants and other skill picks, not counting the slot itself."""
    granted = {k for f in state.features for k in (f.grants_skills or ())}
    return granted | {
        k
        for k in _other_skill_picks(state, feature, slot, ("skill", "skill_tool"))
        if k in rules.SKILL_KEYS
    }


def _had_tools(state, feature, slot):
    """Tools from grants and other tool picks, not counting the slot itself."""
    granted = {k for f in state.features for k in (f.grants_tools or ())}
    return granted | {
        k
        for k in _other_skill_picks(state, feature, slot, ("tool", "skill_tool"))
        if k in rules.TOOL_KEYS
    }


def _tool_values(state, feature, slot):
    taken = _had_tools(state, feature, slot)
    keys = feature.choice_from or rules.TOOL_KEYS
    return [AllowedValue(k, label, k) for k, label in rules.TOOLS if k in keys and k not in taken]


def _skill_values(state, feature, slot):
    taken = _proficient_skills(state, feature, slot)
    keys = feature.choice_from or rules.SKILL_KEYS
    return [
        AllowedValue(k, label, k)
        for k, label, _ability in rules.SKILLS
        if k in keys and k not in taken
    ]


def _mastery_names(state, feature, slot):
    """Lowercased names of the weapons picked in the character's other mastery slots."""
    return {
        s.pick.weapon.name.lower()
        for s in state.slots
        if s.pick is not None
        and s.pick.weapon_id
        and s.feature.choice_kind == "mastery"
        and (s.feature.pk, s.slot) != (feature.pk, slot)
    }


def _mastery_values(character, state, feature, slot):
    taken = _mastery_names(state, feature, slot)
    categories = [k for k, _label in weapons.WEAPON_CATEGORIES]
    keys = [k for k in categories if not feature.choice_from or k in feature.choice_from]
    items = Item.objects.filter(
        club_id=character.club_id,
        retired=False,
        base_item__isnull=True,
        weapon_category__in=keys,
    ).exclude(mastery="")
    items = sorted(items, key=lambda i: (keys.index(i.weapon_category), i.name.lower(), i.pk))
    values, seen = [], set(taken)
    for item in items:
        if item.name.lower() in seen:
            continue
        seen.add(item.name.lower())
        label = dict(weapons.MASTERIES).get(item.mastery, item.mastery)
        values.append(AllowedValue(str(item.pk), f"{item.name} ({label})", item))
    return values


def allowed_values(character, feature, *, slot=None, build=None):
    """Return the values a slot of this feature accepts.

    Skill: the choose-from skills minus skills from grants and other skill picks.
    Expertise: skills the character is proficient in, minus skills with expertise from
    other picks. Feat: the club's active feats in the categories, minus feats picked in
    other slots unless repeatable. Option and subclass: the active ones.
    """
    state = build if build is not None else load_build(character)
    kind = feature.choice_kind
    if kind == "skill":
        taken = _proficient_skills(state, feature, slot)
        keys = feature.choice_from or rules.SKILL_KEYS
        return [
            AllowedValue(k, label, k)
            for k, label, _ability in rules.SKILLS
            if k in keys and k not in taken
        ]
    if kind == "tool":
        return _tool_values(state, feature, slot)
    if kind == "skill_tool":
        return _skill_values(state, feature, slot) + _tool_values(state, feature, slot)
    if kind == "expertise":
        profs = proficiencies(character, build=state).skills
        done = _other_skill_picks(state, feature, slot, ("expertise",))
        keys = feature.choice_from or rules.SKILL_KEYS
        return [
            AllowedValue(k, label, k)
            for k, label, _ability in rules.SKILLS
            if k in profs and k in keys and k not in done
        ]
    if kind == "feat":
        used = {
            s.pick.feat_id
            for s in state.slots
            if s.pick is not None
            and s.pick.feat_id
            and (s.feature.pk, s.slot) != (feature.pk, slot)
        }
        return [
            AllowedValue(str(f.pk), f.name, f)
            for f in state.feats
            if (not feature.choice_from or f.category in feature.choice_from)
            and (f.repeatable or f.pk not in used)
        ]
    if kind == "option":
        found = next((f for f in state.features if f.pk == feature.pk), None)
        options = (
            found.active_options if found is not None else feature.options.filter(is_active=True)
        )
        return [AllowedValue(str(o.pk), o.name, o) for o in options]
    if kind == "subclass":
        subs = state.subclasses.get(feature.character_class_id, ())
        return [AllowedValue(str(s.pk), s.name, s) for s in subs]
    if kind == "mastery":
        return _mastery_values(character, state, feature, slot)
    return []


def validate_pick(character, feature, slot, value, *, build=None):
    """Raise ValidationError unless the value is allowed in the slot.

    The feature must be active for the character and have a choice, the slot must be
    in range, and the value must be allowed. A repeated skill has its own message.
    """
    state = build if build is not None else load_build(character)
    active = any(f.pk == feature.pk for f in state.features)
    if not feature.choice_kind:
        if not (
            active and slot == 0 and value is None and effect_rules.choice_effects(feature.effects)
        ):
            raise ValidationError("This feature is not active for the character.")
        return
    if not active:
        raise ValidationError("This feature is not active for the character.")
    if feature.choice_timing in ("use", "long_rest"):
        raise ValidationError("This choice is made in the play copy.")
    if (feature.pk, slot) not in {(sl.feature.pk, sl.slot) for sl in state.slots}:
        raise ValidationError("That slot does not exist.")
    allowed = allowed_values(character, feature, slot=slot, build=state)
    if any(a.value == value for a in allowed):
        return
    kind = feature.choice_kind
    if (
        kind == "mastery"
        and isinstance(value, Item)
        and value.name.lower() in _mastery_names(state, feature, slot)
    ):
        raise ValidationError(f"{value.name} is already a weapon mastery pick.")
    if (
        kind in ("skill", "skill_tool")
        and value in rules.SKILL_KEYS
        and value in _proficient_skills(state, feature, slot)
    ) or (
        kind in ("tool", "skill_tool")
        and value in rules.TOOL_KEYS
        and value in _had_tools(state, feature, slot)
    ):
        raise ValidationError(f"{rules.choice_key_label(value)} is already a proficiency.")
    raise ValidationError("That value is not allowed here.")


def _value_text(feature, value):
    if value is None:
        return ""
    if feature.choice_kind in rules.KEY_CHOICE_KINDS:
        return rules.choice_key_label(value)
    if feature.choice_kind == "mastery":
        label = dict(weapons.MASTERIES).get(value.mastery)
        return f"{value.name} ({label})" if label else value.name
    return value.name


def _set_value(pick, feature, value):
    pick.skill = ""
    pick.feat = pick.option = pick.subclass = pick.weapon = None
    kind = feature.choice_kind
    if not kind:
        return
    if kind in rules.KEY_CHOICE_KINDS:
        pick.skill = value
    elif kind == "feat":
        pick.feat = value
    elif kind == "option":
        pick.option = value
    elif kind == "mastery":
        pick.weapon = value
    else:
        pick.subclass = value


def effect_source(feature, value):
    """Return the object that holds the choice effects for a pick, or None."""
    kind = feature.choice_kind
    if not kind:
        return feature
    if kind == "feat" or kind == "option":
        return value
    return None


def parts_text(parts, source):
    """Return the parts of a pick in words, such as "Strength +1, Dexterity +1"."""
    if source is None or not parts:
        return ""
    return effects_parts_text(source.effects, parts)


def effects_parts_text(effects, parts):
    """Return the chosen parts of some effects in words, summed per key."""
    texts = []
    for effect in effect_rules.choice_effects(effects):
        keys = effect_rules.chosen_keys(effect, parts)
        target = effect_rules.TARGETS.get(effect.get("target"))
        if not keys or target is None:
            continue
        for key in dict.fromkeys(keys):
            label = target.key_label(key)
            if effect.get("amount") == "fixed":
                total = effect.get("value", 0) * keys.count(key)
                sign = "+" if total >= 0 else "\u2212"
                label += f" {sign}{abs(total)}"
            texts.append(label)
    return ", ".join(texts)


def _pick_source(feature, pick):
    kind = feature.choice_kind
    if not kind:
        return feature
    if kind == "feat":
        return pick.feat
    if kind == "option":
        return pick.option
    return None


def pick_text(feature, pick):
    """Return a pick as text: "<value>: <parts>", only the parts, or only the value."""
    value = pick.value_text() if feature.choice_kind else ""
    parts = parts_text(pick.parts, _pick_source(feature, pick))
    if value and parts:
        return f"{value}: {parts}"
    return value or parts


def _history_text(feature, pick):
    return Truncator(pick_text(feature, pick)).chars(200)


def record_pick(character, feature, slot, value, note, by, *, parts=None, replaces=None):
    """Save a pick and write history. Same value, note and parts write nothing.

    Args:
        by: The Membership who made the pick, or None.
        parts: effect id to list of keys. None means none given: the old parts stay
            when the value is unchanged, else they are cleared. Given parts are
            checked with ``numbers.validate_parts``.
        replaces: An old pick of this slot that the caller deleted. A new row then
            writes a ``changed`` history row instead of ``made``.

    Returns:
        CharacterChoice: the saved pick.
    """
    note = (note or "").strip()
    if len(note) > rules.NOTE_MAX:
        raise ValidationError(f"Note must be {rules.NOTE_MAX} characters or fewer.")
    with transaction.atomic():
        existing = (
            CharacterChoice.objects.select_for_update()
            .filter(character=character, feature=feature, slot=slot)
            .first()
        )
        state = load_build(character)
        validate_pick(character, feature, slot, value, build=state)
        new_text = _value_text(feature, value)
        source = effect_source(feature, value)
        has_effects = source is not None and bool(effect_rules.choice_effects(source.effects))
        if parts is None:
            same = existing is not None and existing.value_text() == new_text
            cleaned = dict(existing.parts) if same and has_effects else {}
        elif has_effects:
            cleaned = numbers.validate_parts(character, source, parts, build=state)
        elif any(parts.values()):
            raise ValidationError("This choice has no parts.")
        else:
            cleaned = {}
        if existing is None:
            pick = CharacterChoice(character=character, feature=feature, slot=slot)
            old_text = ""
            action = CharacterChoiceChange.Action.MADE
            if replaces is not None:
                old_text = _history_text(feature, replaces)
                action = CharacterChoiceChange.Action.CHANGED
        else:
            pick = existing
            old_text = _history_text(feature, existing)
            if (
                existing.value_text() == new_text
                and existing.note == note
                and dict(existing.parts or {}) == cleaned
            ):
                return existing
            action = CharacterChoiceChange.Action.CHANGED
        DeferredChoice.objects.filter(character=character, feature=feature, slot=slot).delete()
        _set_value(pick, feature, value)
        pick.note = note
        pick.parts = cleaned
        pick.pre_automation = False
        pick.chosen_by = by
        pick.chosen_at = timezone.now()
        pick.save()
        CharacterChoiceChange.objects.create(
            character=character,
            feature=feature,
            slot=slot,
            action=action,
            old_value=old_text,
            new_value=_history_text(feature, pick),
            note=note,
            by=by,
        )
        return pick


def replace_picks(character, feature, picks, note, by, *, key_of):
    """Replace every saved pick of a feature with new ones, in one transaction.

    Args:
        picks: list of ``(value, key, parts)``. ``parts`` None keeps the old parts.
        key_of: function that returns the form key of a saved pick.

    A ticked key equal to a saved pick keeps its slot. The other keys fill the freed slots
    in slot order. A freed slot writes one ``changed`` row and no ``cleared`` row.

    Returns:
        list of CharacterChoice: the saved picks.
    """
    with transaction.atomic():
        old = list(
            CharacterChoice.objects.select_for_update()
            .filter(character=character, feature=feature)
            .order_by("slot")
        )
        if len(old) != len(picks):
            raise ValidationError("Pick the same number of cards as before.")
        by_key = {key_of(p): p for p in old}
        plan = []
        fresh = []
        for value, key, parts in picks:
            if key in by_key:
                plan.append((by_key[key].slot, value, parts, None))
            else:
                fresh.append((value, parts))
        kept = {slot for slot, *_ in plan}
        freed = [p for p in old if p.slot not in kept]
        for (value, parts), gone in zip(fresh, freed, strict=True):
            plan.append((gone.slot, value, parts, gone))
        for gone in freed:
            gone.delete()
        return [
            record_pick(character, feature, slot, value, note, by, parts=parts, replaces=replaces)
            for slot, value, parts, replaces in sorted(plan, key=lambda t: t[0])
        ]


def clear_pick(character, feature, slot, by):
    """Delete a pick and write a ``cleared`` history row. The feature may be inactive."""
    with transaction.atomic():
        pick = (
            CharacterChoice.objects.select_for_update()
            .filter(character=character, feature=feature, slot=slot)
            .first()
        )
        if pick is None:
            raise ValidationError("There is no pick to clear.")
        old_text = _history_text(feature, pick)
        note = pick.note
        pick.delete()
        CharacterChoiceChange.objects.create(
            character=character,
            feature=feature,
            slot=slot,
            action=CharacterChoiceChange.Action.CLEARED,
            old_value=old_text,
            note=note,
            by=by,
        )


def deferred_keys(character):
    """Return the set of ``(feature_id, slot)`` the player put off."""
    return set(DeferredChoice.objects.filter(character=character).values_list("feature_id", "slot"))


def split_pending(character, *, build=None):
    """Return ``(open_slots, waiting_slots)``: pending slots and pending parts."""
    waiting_keys = deferred_keys(character)
    open_slots, waiting = [], []
    for s in _pending_items(character, build):
        (waiting if (s.feature.pk, s.slot) in waiting_keys else open_slots).append(s)
    return open_slots, waiting


def _pending_items(character, build):
    state = build if build is not None else load_build(character)
    parts = [
        p
        for p in pending_parts(character, build=state)
        if p.source is not p.feature or not p.feature.choice_kind
    ]
    return [*pending_choices(character, build=state), *parts]


def defer_pick(character, feature, slot, by):
    """Put a pending slot on the Waiting list. Safe to repeat. Changes no build or history."""
    if not any(
        (s.feature.pk, s.slot) == (feature.pk, slot) for s in _pending_items(character, None)
    ):
        raise ValidationError("That choice is not pending.")
    DeferredChoice.objects.get_or_create(
        character=character, feature=feature, slot=slot, defaults={"by": by}
    )


def restore_pick(character, feature, slot):
    """Take a slot off the Waiting list. Safe to repeat."""
    DeferredChoice.objects.filter(character=character, feature=feature, slot=slot).delete()


def _membership(user, character):
    return membership_in(user, character.club_id)


def _is_staff(membership):
    return membership is not None and (membership.is_game_master or membership.is_club_admin)


def can_make_pick(user, character):
    """Superusers, game masters and club admins always. The owner while the character acts."""
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    membership = _membership(user, character)
    if _is_staff(membership):
        return True
    return (
        membership is not None and membership.pk == character.owner_id and life.can_act(character)
    )


def can_correct_pick(user, character):
    """Superusers, game masters and club admins. Never the owner alone."""
    if not getattr(user, "is_authenticated", False):
        return False
    return user.is_superuser or _is_staff(_membership(user, character))
