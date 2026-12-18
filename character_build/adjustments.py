"""Adjustment lines on sheet numbers: who may set them, and the append-only history."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from . import choices
from .models import NumberAdjustment, NumberAdjustmentChange

Action = NumberAdjustmentChange.Action


def can_adjust(user, character):
    """Superusers, game masters and club admins always. The owner while the character acts."""
    return choices.can_make_pick(user, character)


def set_adjustment(character, target, key, amount, note, by):
    """Set the adjustment of one number and write a history row. Return the row.

    Raises ``ValidationError`` for a bad target, key, amount or note. Writes nothing when
    the amount and note do not change.
    """
    note = (note or "").strip()
    with transaction.atomic():
        row = (
            NumberAdjustment.objects.select_for_update()
            .filter(character=character, target=target, key=key)
            .first()
        )
        old_amount = row.amount if row is not None else None
        if row is None:
            row = NumberAdjustment(character=character, target=target, key=key)
        elif (row.amount, row.note) == (amount, note):
            return row
        row.amount, row.note, row.by, row.at = amount, note, by, timezone.now()
        row.full_clean(exclude=["character", "by"])
        row.save()
        NumberAdjustmentChange.objects.create(
            character=character,
            target=target,
            key=key,
            action=Action.SET if old_amount is None else Action.CHANGED,
            old_amount=old_amount,
            new_amount=amount,
            note=note,
            by=by,
        )
    return row


def clear_adjustment(character, target, key, by):
    """Delete the adjustment of one number and write a history row."""
    with transaction.atomic():
        row = (
            NumberAdjustment.objects.select_for_update()
            .filter(character=character, target=target, key=key)
            .first()
        )
        if row is None:
            raise ValidationError("There is no adjustment to clear.")
        NumberAdjustmentChange.objects.create(
            character=character,
            target=target,
            key=key,
            action=Action.CLEARED,
            old_amount=row.amount,
            note=row.note,
            by=by,
        )
        row.delete()


def recent_changes(character, target, key, limit=5):
    """Return the latest history rows of one number, newest first."""
    return list(
        NumberAdjustmentChange.objects.filter(character=character, target=target, key=key)
        .select_related("by__user")
        .order_by("-at", "-id")[:limit]
    )
