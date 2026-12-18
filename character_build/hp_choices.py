"""Writers of hit point rows: choose, undo, clear, set, and replace the hand number.

Every writer locks the character, reads the levels fresh and writes one
``HitPointChange`` for each level it touches.
"""

import secrets

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from character_options import rules
from core import dice
from player_characters import life
from player_characters.models import Character

from . import hit_points
from . import undo as undo_rules
from .build import load_build
from .models import HitPointChange, HitPointLevel

Method = HitPointLevel.Method
Action = HitPointChange.Action

__all__ = [
    "allowed_methods",
    "can_restore_hand",
    "can_undo",
    "choose",
    "clear",
    "history",
    "replace_hand",
    "restore_hand",
    "set_value",
    "undo",
]


def allowed_methods(rule):
    """Return the ways a level may be chosen under a club rule."""
    if rule == "fixed":
        return ["fixed"]
    if rule == "roll":
        return ["roll"]
    return ["fixed", "roll"]


def _locked(character):
    """Lock the character and return it with its fresh levels."""
    locked = Character.objects.select_for_update().get(pk=character.pk)
    return locked, hit_points.levels(locked, build=load_build(locked))


def _pk(value):
    return getattr(value, "pk", value)


def _log(character, action, *, by, lv=None, **fields):
    option = lv.character_class if lv is not None else None
    return HitPointChange.objects.create(
        character=character,
        character_class=option,
        class_name=lv.class_name if lv is not None else "",
        class_level=lv.class_level if lv is not None else None,
        action=action,
        by=by,
        **fields,
    )


def _need_note(note):
    note = (note or "").strip()
    if not note:
        raise ValidationError("Write a note to say why you change these hit points.")
    if len(note) > rules.NOTE_MAX:
        raise ValidationError(f"Keep the note to {rules.NOTE_MAX} characters.")
    return note


def _resolve(picks, by_key, allowed):
    """Return [(LevelHp, method)] for the picks. Raise for a bad pick."""
    seen = set()
    out = []
    for pick in picks:
        option, level, method = pick
        key = (_pk(option), int(level))
        if key in seen:
            raise ValidationError("Each level can be chosen once.")
        seen.add(key)
        lv = by_key.get(key)
        if lv is None:
            raise ValidationError("That level does not exist.")
        if lv.die is None:
            raise ValidationError(f"Ask a club admin to set the hit die of {lv.class_name}.")
        if method not in allowed:
            raise ValidationError("The club rule does not allow that way to choose.")
        out.append((lv, method))
    return out


def _value(lv, method, rng):
    if method == "fixed":
        return Method.FIXED.value, hit_points.fixed_value(lv.die)
    rng = rng or secrets.SystemRandom()
    return Method.ROLLED.value, dice.roll(f"1d{lv.die}", rng).total


def _create_row(character, lv, method, rng, by, now):
    kind, value = _value(lv, method, rng)
    row = HitPointLevel.objects.create(
        character=character,
        character_class=lv.character_class,
        class_level=lv.class_level,
        method=kind,
        die=lv.die,
        value=value,
        by=by,
        at=now,
    )
    _log(
        character,
        Action.SET,
        by=by,
        lv=lv,
        old_method=lv.method or "",
        old_value=lv.value,
        new_method=kind,
        new_value=value,
        at=now,
    )
    return row


def choose(character, picks, *, by, rng=None):
    """Choose hit points for pending levels. A pick is (class, class level, method)."""
    with transaction.atomic():
        locked, levels = _locked(character)
        if not hit_points.can_choose(by, locked):
            raise ValidationError("You cannot choose hit points for this character.")
        if not picks:
            raise ValidationError("Choose at least one level.")
        by_key = {(lv.character_class.pk, lv.class_level): lv for lv in levels if lv.pending}
        chosen = _resolve(picks, by_key, allowed_methods(hit_points.rule_for(locked.club)))
        now = timezone.now()
        return [_create_row(locked, lv, method, rng, by, now) for lv, method in chosen]


def can_undo(membership, row, *, now=None):
    """True when this member may take the row back: staff at any time, the owner for 24 hours."""
    if membership is None or row is None or row.method == Method.HAND:
        return False
    character = row.character
    if hit_points.can_correct(membership, character):
        return True
    if membership.club_id != character.club_id or character.owner_id != membership.pk:
        return False
    if row.method != Method.FIXED or row.by_id != membership.pk or not life.can_act(character):
        return False
    return (now or timezone.now()) - row.at < undo_rules.UNDO_WINDOW


def _drop(row, *, by, note):
    with transaction.atomic():
        locked, levels = _locked(row.character)
        current = HitPointLevel.objects.filter(pk=row.pk, character=locked).first()
        if current is None:
            raise ValidationError("That level was already cleared.")
        lv = next(
            (
                x
                for x in levels
                if x.character_class
                and x.character_class.pk == current.character_class_id
                and x.class_level == current.class_level
            ),
            None,
        )
        _log(
            locked,
            Action.CLEARED,
            by=by,
            lv=lv,
            old_method=current.method,
            old_value=current.value,
            note=note,
        )
        current.delete()


def undo(row, *, by, now=None):
    """The owner takes back a fixed level. The level is pending again."""
    if not can_undo(by, row, now=now):
        raise ValidationError("You cannot undo this level now.")
    _drop(row, by=by, note="")


def clear(row, *, by, note):
    """A GM or club admin clears a level, with a note."""
    if row.method == Method.HAND:
        raise ValidationError("A hand-entered level changes only with the hand number.")
    if not hit_points.can_correct(by, row.character):
        raise ValidationError("Only a game master or club admin can clear a level.")
    _drop(row, by=by, note=_need_note(note))


def set_value(character, character_class, class_level, value, *, by, note):
    """A GM or club admin sets a level to a value from 1 to the hit die, with a note."""
    note = _need_note(note)
    with transaction.atomic():
        locked, levels = _locked(character)
        if not hit_points.can_correct(by, locked):
            raise ValidationError("Only a game master or club admin can set a level.")
        key = (_pk(character_class), int(class_level))
        lv = next(
            (
                x
                for x in levels
                if x.character_class and (x.character_class.pk, x.class_level) == key
            ),
            None,
        )
        if lv is None:
            raise ValidationError("That level does not exist.")
        if lv.first_level or lv.method == Method.HAND:
            raise ValidationError("This level is part of the full die or the hand number.")
        if lv.die is None:
            raise ValidationError(f"Ask a club admin to set the hit die of {lv.class_name}.")
        if not 1 <= int(value) <= lv.die:
            raise ValidationError(f"Enter a value from 1 to {lv.die}.")
        now = timezone.now()
        row, _ = HitPointLevel.objects.update_or_create(
            character=locked,
            character_class=lv.character_class,
            class_level=lv.class_level,
            defaults={
                "method": Method.SET,
                "die": lv.die,
                "value": int(value),
                "note": note,
                "by": by,
                "at": now,
            },
        )
        _log(
            locked,
            Action.SET,
            by=by,
            lv=lv,
            old_method=lv.method or "",
            old_value=lv.value,
            new_method=Method.SET.value,
            new_value=int(value),
            note=note,
            at=now,
        )
        return row


def replace_hand(character, picks, *, by, rng=None):
    """Give every hand level a value and blank the hand number. The history keeps it."""
    with transaction.atomic():
        locked, levels = _locked(character)
        if not hit_points.can_choose(by, locked):
            raise ValidationError("You cannot choose hit points for this character.")
        if not hit_points.has_hand_number(locked):
            raise ValidationError("This character has no hand-entered number.")
        missing = sorted({lv.class_name for lv in levels if lv.die is None})
        if missing:
            raise ValidationError(f"Ask a club admin to set the hit die of {', '.join(missing)}.")
        hand = {
            (lv.character_class.pk, lv.class_level): lv
            for lv in levels
            if lv.method == Method.HAND and not lv.first_level
        }
        keys = {(_pk(p[0]), int(p[1])) for p in picks}
        if keys != set(hand) or len(keys) != len(picks):
            raise ValidationError("Choose every level of the hand-entered number.")
        chosen = _resolve(picks, hand, allowed_methods(hit_points.rule_for(locked.club)))
        now = timezone.now()
        old_max = locked.max_hp
        HitPointLevel.objects.filter(character=locked, method=Method.HAND).delete()
        rows = []
        for lv, method in chosen:
            kind, value = _value(lv, method, rng)
            rows.append(
                HitPointLevel.objects.create(
                    character=locked,
                    character_class=lv.character_class,
                    class_level=lv.class_level,
                    method=kind,
                    die=lv.die,
                    value=value,
                    by=by,
                    at=now,
                )
            )
            _log(
                locked,
                Action.HAND_REPLACED,
                by=by,
                lv=lv,
                old_method=Method.HAND.value,
                new_method=kind,
                new_value=value,
                old_max_hp=old_max,
                new_max_hp=None,
                at=now,
            )
        if not chosen:
            _log(
                locked,
                Action.HAND_REPLACED,
                by=by,
                old_max_hp=old_max,
                new_max_hp=None,
                at=now,
            )
        locked.max_hp = None
        locked.save(update_fields=["max_hp"])
        return rows


def _open_batch(character):
    """Return the changes of the newest replace with no restore after it, or []."""
    last = (
        HitPointChange.objects.filter(
            character=character, action__in=[Action.HAND_REPLACED, Action.HAND_RESTORED]
        )
        .order_by("-at", "-id")
        .first()
    )
    if last is None or last.action != Action.HAND_REPLACED:
        return []
    return list(
        HitPointChange.objects.filter(
            character=character, action=Action.HAND_REPLACED, at=last.at
        ).select_related("character_class")
    )


def can_restore_hand(membership, character, *, now=None):
    """True when the hand number can come back and this member may do it."""
    if character.max_hp is not None or not _open_batch(character):
        return False
    if hit_points.can_correct(membership, character):
        return True
    if not hit_points.can_choose(membership, character):
        return False
    batch = _open_batch(character)
    return (now or timezone.now()) - batch[0].at < undo_rules.UNDO_WINDOW


def restore_hand(character, *, by, note="", now=None):
    """Put the hand number back. Replaced levels become hand levels again."""
    with transaction.atomic():
        locked, levels = _locked(character)
        if not can_restore_hand(by, locked, now=now):
            raise ValidationError("You cannot put back the hand number now.")
        batch = _open_batch(locked)
        existing = {
            (lv.character_class.pk, lv.class_level): lv
            for lv in levels
            if lv.character_class is not None
        }
        at = timezone.now()
        old_max = batch[0].old_max_hp
        for change in batch:
            key = (change.character_class_id, change.class_level)
            lv = existing.get(key)
            if lv is None:
                continue
            HitPointLevel.objects.filter(
                character=locked,
                character_class=lv.character_class,
                class_level=lv.class_level,
            ).delete()
            HitPointLevel.objects.create(
                character=locked,
                character_class=lv.character_class,
                class_level=lv.class_level,
                method=Method.HAND,
                by=by,
                at=at,
            )
            _log(
                locked,
                Action.HAND_RESTORED,
                by=by,
                lv=lv,
                old_method=change.new_method,
                old_value=change.new_value,
                new_method=Method.HAND.value,
                old_max_hp=None,
                new_max_hp=old_max,
                note=note,
                at=at,
            )
        if not any(c.class_level is not None for c in batch):
            _log(
                locked,
                Action.HAND_RESTORED,
                by=by,
                old_max_hp=None,
                new_max_hp=old_max,
                note=note,
                at=at,
            )
        locked.max_hp = old_max
        locked.save(update_fields=["max_hp"])


def history(character):
    """Return the changes of a character, newest first."""
    return list(HitPointChange.objects.filter(character=character).select_related("by__user"))
