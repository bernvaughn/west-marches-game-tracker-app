"""Who may undo a pick, and for how long."""

from datetime import timedelta

from django.utils import timezone

from player_characters import life

from . import choices

UNDO_WINDOW = timedelta(hours=24)


def can_undo(user, character, pick, *, now=None):
    """Return True when the user may clear this pick.

    Staff may clear any pick. While the character can act, the owner may clear
    mastery picks at any time and their own other picks for 24 hours.
    """
    if pick is None or not getattr(user, "is_authenticated", False):
        return False
    if choices.can_correct_pick(user, character):
        return True
    membership = choices._membership(user, character)
    if membership is None or membership.pk != character.owner_id:
        return False
    if not life.can_act(character):
        return False
    if pick.weapon_id is not None:
        return True
    if pick.chosen_by_id != membership.pk:
        return False
    now = now or timezone.now()
    return now - pick.chosen_at < UNDO_WINDOW
