"""Switch a character's AC between entered by hand and worked out."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from character_build import adjustments, choices, numbers, undo

from . import worn
from .models import AcChange, CharacterAc

Method = CharacterAc.Method


def current(character):
    """Return the method now in force: ``hand`` or ``worked``."""
    return worn.worn_state(character).method


def preview(character, to):
    """Return a ``Change`` of the AC total if the method were ``to``."""
    before = numbers.sheet_numbers(character)[("ac", "")].total
    state = worn.worn_state(character) if to == Method.WORKED else None
    after = numbers.sheet_numbers(character, worn=state)[("ac", "")].total
    return numbers.Change("Armor class", before, after)


def can_work_out(user, character):
    """Return True when the user may switch this character to worked out."""
    return adjustments.can_adjust(user, character)


def can_go_back(user, character, *, now=None):
    """Return True when the user may go back to entered by hand.

    A game master, club admin or superuser may at any time. The owner may for 24 hours
    after the switch.
    """
    if not adjustments.can_adjust(user, character):
        return False
    if choices.can_correct_pick(user, character):
        return True
    row = CharacterAc.objects.filter(character=character).first()
    if row is None:
        return False
    return (now or timezone.now()) - row.at < undo.UNDO_WINDOW


def switch(character, to, by):
    """Set the AC method and write an ``AcChange`` row.

    Raises:
        ValidationError: when the method is already ``to``.
    """
    if to not in Method.values:
        raise ValidationError("Unknown AC method.")
    with transaction.atomic():
        row, _created = CharacterAc.objects.select_for_update().get_or_create(character=character)
        if row.method == to:
            raise ValidationError(f"AC is already {Method(to).label.lower()}.")
        row.method, row.by, row.at = to, by, timezone.now()
        row.save()
        character._state.fields_cache.pop("ac_method", None)
        AcChange.objects.create(character=character, kind=to, by=by, at=row.at)
    return row
