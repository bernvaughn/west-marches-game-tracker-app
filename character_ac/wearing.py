"""Mark an owned item as worn for AC, or clear the mark. Each change writes an ``AcChange``."""

from django.db import transaction
from django.utils import timezone

from items import armor
from ledger import services as ledger_services

from .models import AcChange, WornItem


class WearError(Exception):
    """The mark cannot be set."""


def _log(character, kind, item, role, by):
    AcChange.objects.create(character=character, kind=kind, item=item, role=role, by=by)


def set_mark(character, item, role, by):
    """Mark ``item`` as ``role`` for AC. A new armor or shield replaces the old one."""
    if role not in armor.roles_for(item):
        raise WearError(f"This item cannot count as {role}.")
    if ledger_services.item_quantities(character).get(item.pk, 0) < 1:
        raise WearError("The character holds none of this item.")
    with transaction.atomic():
        marks = list(WornItem.objects.select_for_update().filter(character=character))
        current = next((m for m in marks if m.item_id == item.pk), None)
        if current is not None and current.role == role:
            return current
        if role in ("armor", "shield"):
            for old in marks:
                if old.role == role and old.item_id != item.pk:
                    old_item, old_role = old.item, old.role
                    old.delete()
                    _log(character, AcChange.Kind.REMOVED, old_item, old_role, by)
        if current is not None:
            _log(character, AcChange.Kind.REMOVED, item, current.role, by)
            current.role, current.by, current.at = role, by, timezone.now()
            current.save()
            row = current
        else:
            row = WornItem.objects.create(
                character=character, item=item, role=role, by=by, at=timezone.now()
            )
        _log(character, AcChange.Kind.WORN, item, role, by)
        return row


def clear_mark(character, item, by):
    """Remove the mark of ``item``. Return the old role, or None when there was no mark."""
    with transaction.atomic():
        mark = WornItem.objects.select_for_update().filter(character=character, item=item).first()
        if mark is None:
            return None
        role = mark.role
        mark.delete()
        _log(character, AcChange.Kind.REMOVED, item, role, by)
        return role
