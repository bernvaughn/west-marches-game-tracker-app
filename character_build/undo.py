"""Who may undo a pick, and for how long."""

from datetime import timedelta

from django.utils import timezone

from player_characters import life

from . import choices

UNDO_WINDOW = timedelta(hours=24)


def can_undo(user, character, pick, *, now=None):
    """Return True when the user may clear this pick.

    A game master, club admin or superuser may at any time. The owner may for 24
    hours, on a pick the owner made, while the character can act.
    """
    if pick is None or not getattr(user, "is_authenticated", False):
        return False
    if choices.can_correct_pick(user, character):
        return True
    membership = choices._membership(user, character)
    if membership is None or membership.pk != character.owner_id:
        return False
    if pick.chosen_by_id != membership.pk or not life.can_act(character):
        return False
    now = now or timezone.now()
    return now - pick.chosen_at < UNDO_WINDOW
