"""The one write path for a play copy's state. Every change writes one change row."""

import copy as copylib

from django.db import transaction

from player_characters import life

from . import state as state_mod
from .models import SUMMARY_MAX, PlayCopy, PlayCopyChange


class ReadOnlyCopy(Exception):
    """Raised when a copy is deleted or its character cannot act."""


def _lock(play_copy):
    locked = PlayCopy.objects.select_for_update().select_related("character").get(pk=play_copy.pk)
    if locked.deleted_at is not None or not life.can_act(locked.character):
        raise ReadOnlyCopy("This play copy is read only.")
    return locked


def apply_change(play_copy, *, by, kind, box_key, summary, mutate):
    """Lock the copy, run ``mutate(state) -> state``, save it and write one change row."""
    with transaction.atomic():
        locked = _lock(play_copy)
        before = state_mod.clean(locked.state, locked.snapshot)
        after = state_mod.clean(mutate(copylib.deepcopy(before)), locked.snapshot)
        locked.state = after
        locked.save(update_fields=["state", "updated_at"])
        change = PlayCopyChange.objects.create(
            play_copy=locked,
            kind=kind,
            box_key=box_key,
            summary=summary[:SUMMARY_MAX],
            before=before,
            after=after,
            by=by,
        )
    play_copy.state = after
    return change


def undo_last(play_copy, *, by):
    """Take back the newest change that is not an undo and not yet undone.

    Return the new ``undo`` row, or None when nothing is left to take back.
    """
    with transaction.atomic():
        locked = _lock(play_copy)
        target = (
            PlayCopyChange.objects.filter(play_copy=locked, undone_by__isnull=True)
            .exclude(kind=PlayCopyChange.Kind.UNDO)
            .first()
        )
        if target is None:
            return None
        before = state_mod.clean(locked.state, locked.snapshot)
        after = state_mod.clean(target.before, locked.snapshot)
        locked.state = after
        locked.save(update_fields=["state", "updated_at"])
        change = PlayCopyChange.objects.create(
            play_copy=locked,
            kind=PlayCopyChange.Kind.UNDO,
            box_key=target.box_key,
            summary=f"Undo: {target.summary}"[:SUMMARY_MAX],
            before=before,
            after=after,
            undoes=target,
            by=by,
        )
    play_copy.state = after
    return change
