"""Ability score services: club rules, rolls, assignment, preview, undo and history.

The six stored score fields of a character are the base. ``Character.ability_method``
says how the base was made. A blank method with stored scores is a hand base.
"""

import copy
import dataclasses
import secrets

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from core import dice
from player_characters import life
from player_characters.models import Character

from . import ability_methods, choices, numbers
from . import undo as undo_rules
from .models import AbilityRoll, AbilityScoreChange, ClubAbilityRules, NewCharacterRoll

_SWITCH = {
    "roll": "roll_on",
    "array": "array_on",
    "point_buy": "point_buy_on",
    "free": "free_on",
}


def rules_for(club):
    """Return the club's saved rules, or unsaved defaults. Writes nothing."""
    saved = ClubAbilityRules.objects.filter(club=club).first()
    return saved if saved is not None else ClubAbilityRules(club=club)


def latest_roll(character):
    """Return the newest roll of the character, or None."""
    return AbilityRoll.objects.filter(character=character).first()


def latest_change(character):
    return AbilityScoreChange.objects.filter(character=character).first()


def _unused_roll(character):
    """Return the latest roll when no assignment of it stands."""
    roll = latest_roll(character)
    if roll is None:
        return None
    last = AbilityScoreChange.objects.filter(character=character, roll=roll).first()
    if last is None or last.action == AbilityScoreChange.Action.UNDONE:
        return roll
    return None


def _is_staff(user, character):
    return choices.can_correct_pick(user, character)


def _is_owner(user, character):
    membership = choices._membership(user, character)
    return membership is not None and membership.pk == character.owner_id


def _stored(character):
    return {key: getattr(character, key) for key in ability_methods.ability_keys()}


def _has_scores(character):
    return any(value is not None for value in _stored(character).values())


def methods_for(user, character):
    """Return the methods this user may use now, as a list of method keys."""
    if not getattr(user, "is_authenticated", False):
        return []
    if _is_staff(user, character):
        return list(ability_methods.METHODS)
    if not _is_owner(user, character) or not life.can_act(character):
        return []
    if _unused_roll(character) is not None:
        return ["roll"]
    if character.ability_method:
        return []
    saved = rules_for(character.club)
    enabled = [m for m in ability_methods.METHODS if getattr(saved, _SWITCH[m])]
    if _has_scores(character):
        return [m for m in enabled if m != "roll"]
    return enabled


def can_roll(user, character):
    """Return True when this user may make a roll for the character now."""
    if not getattr(user, "is_authenticated", False):
        return False
    if _is_staff(user, character):
        return True
    return _owner_may_roll(user, character)


def _owner_may_roll(user, character):
    return (
        _is_owner(user, character)
        and life.can_act(character)
        and rules_for(character.club).roll_on
        and not character.ability_method
        and not _has_scores(character)
        and not AbilityRoll.objects.filter(character=character).exists()
    )


def _locked(character):
    return Character.objects.select_for_update().get(pk=character.pk)


def _sync(character, locked):
    for field in (*ability_methods.ability_keys(), "ability_method"):
        setattr(character, field, getattr(locked, field))


def _staff_member(member):
    return member is not None and (member.is_game_master or member.is_club_admin)


def roll(character, *, by, note="", rng=None):
    """Roll six ability scores and keep the roll. Return the ``AbilityRoll``.

    Args:
        by: The ``Membership`` that rolls.

    Raises:
        ValidationError: when this member may not roll now, or a repeat roll has no note.
    """
    with transaction.atomic():
        locked = _locked(character)
        exists = AbilityRoll.objects.filter(character=locked).exists()
        if by is not None and not _staff_member(by):
            fresh = not exists and not locked.ability_method and not _has_scores(locked)
            allowed = (
                by.pk == locked.owner_id
                and fresh
                and life.can_act(locked)
                and rules_for(locked.club).roll_on
            )
            if not allowed:
                raise ValidationError("You cannot roll for this character now.")
        note = (note or "").strip()
        if exists and not note:
            raise ValidationError("Write a note to say why you roll again.")
        formula = rules_for(locked.club).roll_formula
        source = rng or secrets.SystemRandom()
        results = [dice.roll(formula, source) for _ in range(6)]
        return AbilityRoll.objects.create(
            character=locked,
            formula=dice.short(formula),
            results=[r.as_dict() for r in results],
            totals=[r.total for r in results],
            note=note,
            by=by,
        )


def methods_for_new(membership):
    """Return the methods the club switched on, in ``METHODS`` order. Staff get no extras."""
    saved = rules_for(membership.club)
    return [m for m in ability_methods.METHODS if getattr(saved, _SWITCH[m])]


def open_new_roll(membership):
    """Return this member's open new-character roll, or None."""
    return NewCharacterRoll.objects.filter(membership=membership, character__isnull=True).first()


def roll_new(membership, rng=None):
    """Return the open roll, or roll six scores and keep them as the open roll.

    Raises:
        ValidationError: when there is no open roll and the club has roll off.
    """
    existing = open_new_roll(membership)
    if existing is not None:
        return existing
    rules = rules_for(membership.club)
    if not rules.roll_on:
        raise ValidationError("You cannot roll here.")
    source = rng or secrets.SystemRandom()
    results = [dice.roll(rules.roll_formula, source) for _ in range(6)]
    try:
        with transaction.atomic():
            return NewCharacterRoll.objects.create(
                membership=membership,
                formula=dice.short(rules.roll_formula),
                results=[r.as_dict() for r in results],
                totals=[r.total for r in results],
            )
    except IntegrityError:
        existing = open_new_roll(membership)
        if existing is None:
            raise
        return existing


def claim_new_roll(character, membership):
    """Give the character the member's open roll as an ``AbilityRoll``. None if no open roll."""
    with transaction.atomic():
        open_roll = (
            NewCharacterRoll.objects.select_for_update()
            .filter(membership=membership, character__isnull=True)
            .first()
        )
        if open_roll is None:
            return None
        kept = AbilityRoll.objects.create(
            character=character,
            formula=open_roll.formula,
            results=open_roll.results,
            totals=open_roll.totals,
            at=open_roll.at,
            by=membership,
            note="Rolled on the new-character form",
        )
        open_roll.character = character
        open_roll.save(update_fields=["character"])
        return kept


def preview(character, method, scores, *, build=None):
    """Return a ``numbers.Change`` for each number that moves. Writes nothing."""
    state = build if build is not None else numbers._state_of(character)
    changed = copy.copy(character)
    for key, value in scores.items():
        setattr(changed, key, value)
    changed.ability_method = method
    before = numbers._compute(state)
    after = numbers._compute(dataclasses.replace(state, character=changed))
    return [
        numbers.Change(after[k].label, before[k].total, after[k].total)
        for k in after
        if before[k].total != after[k].total
    ]


def _snapshot(character):
    return {k: getattr(character, k) for k in ability_methods.ability_keys()}


def assign(character, method, scores, *, by, roll=None, note=""):
    """Validate and store a method and its scores. Return the ``AbilityScoreChange``.

    Raises:
        ValidationError: with every message.
    """
    with transaction.atomic():
        locked = _locked(character)
        saved = rules_for(locked.club)
        if method == "roll":
            current = latest_roll(locked)
            if roll is None or current is None or roll.pk != current.pk:
                raise ValidationError("Assign your latest roll.")
        cleaned = ability_methods.validate(method, scores, rules=saved, roll=roll)
        note = (note or "").strip()
        if (by is None or by.pk != locked.owner_id) and not note:
            raise ValidationError("Write a note to say why you change these scores.")
        old_method = locked.ability_method
        old_scores = _snapshot(locked)
        for key, value in cleaned.items():
            setattr(locked, key, value)
        locked.ability_method = method
        locked.save(update_fields=[*cleaned, "ability_method"])
        _sync(character, locked)
        action = AbilityScoreChange.Action
        return AbilityScoreChange.objects.create(
            character=locked,
            action=action.SET if not old_method else action.CHANGED,
            old_method=old_method,
            new_method=method,
            old_scores=old_scores,
            new_scores=cleaned,
            roll=roll if method == "roll" else None,
            note=note,
            by=by,
        )


def _undoable(character):
    row = latest_change(character)
    if row is None or row.action == AbilityScoreChange.Action.UNDONE:
        return None
    return row


def can_undo(user, character, *, now=None):
    """Return True when the user may undo the latest change.

    Staff may at any time. The owner may for 24 hours, on their own change, while the
    character can act.
    """
    row = _undoable(character)
    if row is None or not getattr(user, "is_authenticated", False):
        return False
    if _is_staff(user, character):
        return True
    if not _is_owner(user, character) or not life.can_act(character):
        return False
    if row.by_id != character.owner_id:
        return False
    return (now or timezone.now()) - row.at < undo_rules.UNDO_WINDOW


def undo(character, *, by, note=""):
    """Put back the scores and method before the latest change. Keeps every roll."""
    with transaction.atomic():
        locked = _locked(character)
        row = _undoable(locked)
        if row is None:
            raise ValidationError("There is nothing to undo.")
        current = _snapshot(locked)
        current_method = locked.ability_method
        for key, value in row.old_scores.items():
            setattr(locked, key, value)
        locked.ability_method = row.old_method
        locked.save(update_fields=[*row.old_scores, "ability_method"])
        _sync(character, locked)
        return AbilityScoreChange.objects.create(
            character=locked,
            action=AbilityScoreChange.Action.UNDONE,
            old_method=current_method,
            new_method=row.old_method,
            old_scores=current,
            new_scores=row.old_scores,
            roll=row.roll,
            note=(note or "").strip(),
            by=by,
        )


def history(character):
    """Return rolls and changes merged, newest first, as dicts with ``kind`` and ``row``."""
    rolls = AbilityRoll.objects.filter(character=character).select_related("by__user")
    changes = AbilityScoreChange.objects.filter(character=character).select_related(
        "by__user", "roll"
    )
    entries = [{"kind": "roll", "at": r.at, "id": r.pk, "row": r} for r in rolls]
    entries += [{"kind": "change", "at": c.at, "id": c.pk, "row": c} for c in changes]
    entries.sort(key=lambda e: (e["at"], e["kind"] == "change", e["id"]), reverse=True)
    return entries


__all__ = [
    "assign",
    "can_roll",
    "can_undo",
    "history",
    "claim_new_roll",
    "latest_roll",
    "methods_for",
    "methods_for_new",
    "open_new_roll",
    "preview",
    "roll",
    "roll_new",
    "rules_for",
    "undo",
]
