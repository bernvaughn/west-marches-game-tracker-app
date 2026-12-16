"""Allowed values, validation and writes for character picks, plus who may pick."""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import Membership
from character_options import rules
from player_characters import life

from .build import load_build, pending_choices, proficiencies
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
    return granted | _other_skill_picks(state, feature, slot, ("skill",))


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
    return []


def validate_pick(character, feature, slot, value, *, build=None):
    """Raise ValidationError unless the value is allowed in the slot.

    The feature must be active for the character and have a choice, the slot must be
    in range, and the value must be allowed. A repeated skill has its own message.
    """
    state = build if build is not None else load_build(character)
    if not feature.choice_kind or not any(f.pk == feature.pk for f in state.features):
        raise ValidationError("This feature is not active for the character.")
    if not 0 <= slot < feature.choice_count:
        raise ValidationError("That slot does not exist.")
    allowed = allowed_values(character, feature, slot=slot, build=state)
    if any(a.value == value for a in allowed):
        return
    if (
        feature.choice_kind == "skill"
        and value in rules.SKILL_KEYS
        and value in _proficient_skills(state, feature, slot)
    ):
        raise ValidationError(f"{rules.skill_label(value)} is already a proficiency.")
    raise ValidationError("That value is not allowed here.")


def _value_text(feature, value):
    if feature.choice_kind in ("skill", "expertise"):
        return rules.skill_label(value)
    return value.name


def _set_value(pick, feature, value):
    pick.skill = ""
    pick.feat = pick.option = pick.subclass = None
    kind = feature.choice_kind
    if kind in ("skill", "expertise"):
        pick.skill = value
    elif kind == "feat":
        pick.feat = value
    elif kind == "option":
        pick.option = value
    else:
        pick.subclass = value


def record_pick(character, feature, slot, value, note, by):
    """Save a pick and write history. Same value and note write nothing.

    Args:
        by: The Membership who made the pick, or None.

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
        validate_pick(character, feature, slot, value)
        new_text = _value_text(feature, value)
        if existing is None:
            pick = CharacterChoice(character=character, feature=feature, slot=slot)
            old_text = ""
            action = CharacterChoiceChange.Action.MADE
        else:
            pick = existing
            old_text = existing.value_text()
            if old_text == new_text and existing.note == note:
                return existing
            action = CharacterChoiceChange.Action.CHANGED
        DeferredChoice.objects.filter(character=character, feature=feature, slot=slot).delete()
        _set_value(pick, feature, value)
        pick.note = note
        pick.chosen_by = by
        pick.chosen_at = timezone.now()
        pick.save()
        CharacterChoiceChange.objects.create(
            character=character,
            feature=feature,
            slot=slot,
            action=action,
            old_value=old_text,
            new_value=new_text,
            note=note,
            by=by,
        )
        return pick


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
        old_text = pick.value_text()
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
    """Return ``(open_slots, waiting_slots)`` from the pending slots."""
    waiting_keys = deferred_keys(character)
    open_slots, waiting = [], []
    for s in pending_choices(character, build=build):
        (waiting if (s.feature.pk, s.slot) in waiting_keys else open_slots).append(s)
    return open_slots, waiting


def defer_pick(character, feature, slot, by):
    """Put a pending slot on the Waiting list. Safe to repeat. Changes no build or history."""
    if not any((s.feature.pk, s.slot) == (feature.pk, slot) for s in pending_choices(character)):
        raise ValidationError("That choice is not pending.")
    DeferredChoice.objects.get_or_create(
        character=character, feature=feature, slot=slot, defaults={"by": by}
    )


def restore_pick(character, feature, slot):
    """Take a slot off the Waiting list. Safe to repeat."""
    DeferredChoice.objects.filter(character=character, feature=feature, slot=slot).delete()


def _membership(user, character):
    return Membership.objects.current().filter(user=user, club_id=character.club_id).first()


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
