"""Validate and record player XP adjustments."""

from django.core.exceptions import PermissionDenied
from django.db import transaction

from accounts.permissions import membership_in
from player_characters.access import owns_character
from player_characters.life import can_act
from player_characters.models import Character
from player_items.notices import notify_decision
from rewards.models import SelfXP
from rewards.states import played_sessions

MAX_XP_CAP = 10_000_000
MAX_XP_STEP = 1_000_000
ACTIONS = ("add", "subtract", "set")
NOTE_MAX = 500


class XPError(Exception):
    """A player-facing XP validation error."""


class BlankXPError(XPError):
    """An XP delta needs an existing total."""


def new_total(current: int | None, action: str, amount: int) -> int:
    if action not in ACTIONS:
        raise XPError("Choose whether to add, subtract or set XP.")

    if action == "set":
        if not isinstance(amount, int) or isinstance(amount, bool) or not 0 <= amount <= MAX_XP_CAP:
            raise XPError(f"Enter a whole number between 0 and {MAX_XP_CAP:,}.")
        if amount == current:
            raise XPError(f"XP is already {current:,}.")
        return amount

    if not isinstance(amount, int) or isinstance(amount, bool) or not 1 <= amount <= MAX_XP_STEP:
        raise XPError(f"Enter a whole number between 1 and {MAX_XP_STEP:,}.")
    if current is None:
        raise BlankXPError("This character has no XP yet. Set a total first.")

    total = current + amount if action == "add" else current - amount
    if total < 0:
        raise XPError("XP cannot go below 0.")
    if total > MAX_XP_CAP:
        raise XPError(f"Total XP would exceed {MAX_XP_CAP:,}.")
    return total


def can_adjust_xp(user, character):
    """The owner, or a game master or club admin of the character's club. Not for the dead."""
    if not can_act(character):
        return False
    if owns_character(user, character):
        return True
    member = membership_in(user, character.club_id)
    return bool(member and (member.is_game_master or member.is_club_admin))


def recent_xp_changes(character, limit=5):
    return list(SelfXP.objects.filter(character=character).select_related("added_by")[:limit])


def adjust_xp(character, *, action, amount, user, club, note=""):
    """Save the total and its audit row together, then return the old and new totals."""
    with transaction.atomic():
        locked = (
            Character.objects.select_for_update()
            .select_related("owner")
            .get(pk=character.pk, club=club)
        )
        if not can_adjust_xp(user, locked):
            raise PermissionDenied

        note = (note or "").strip()
        by_owner = owns_character(user, locked)
        if not by_owner and not note:
            raise XPError("Write a note that says why you change the XP.")

        old = locked.xp
        total = new_total(old, action, amount)
        locked.xp = total
        locked.save(update_fields=["xp"])

        session = None
        kind = SelfXP.Kind.CORRECTED
        if by_owner and action == "add":
            sessions = played_sessions(club, [locked.pk])[locked.pk]
            session = sessions[0] if sessions else None
            kind = SelfXP.Kind.ADDED
        SelfXP.objects.create(
            character=locked,
            session=session,
            kind=kind,
            amount=total - (old or 0),
            added_by=user,
            note=note,
        )
        if not by_owner:
            notify_decision(
                locked.owner,
                locked,
                f"{user} changed {locked.name}'s XP from {old or 0:,} to {total:,}. Note: {note}",
            )
    return old, total
