"""Inventory lock helpers: starting_items_done, open_step, mark/undo starting items done."""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from accounts.permissions import is_club_admin
from starting_equipment.magic import active_template, magic_claim_done
from starting_equipment.services import would_grant


def starting_items_done(character) -> bool:
    """
    Return True when the character's starting items step is fully done.

    Order (cheap first):
    1. Admin mark done (starting_items_marked_done_at set)
    2. Regular claim done (starting_equipment_claimed) or nothing to grant
    3. Magic claim done (magic_claim_done)

    The admin mark overrides both claims; it does not rewrite them.
    """
    if character is None:
        return True

    # Admin mark overrides both claims
    if character.starting_items_marked_done_at:
        return True

    # Regular claim: either already claimed, or template would grant nothing
    regular_done = character.starting_equipment_claimed or not would_grant(
        character, active_template(character.club_id)
    )

    # Magic claim
    magic_done = magic_claim_done(character)

    return regular_done and magic_done


def open_step(character) -> str | None:
    """
    Return which starting step is open for the character.

    Returns:
        "regular" - regular starting equipment claim is open
        "magic" - magic starting items step is open
        None - both steps are done (or character is None)
    """
    if character is None:
        return None

    # Admin mark overrides both
    if character.starting_items_marked_done_at:
        return None

    # Regular step open?
    template = active_template(character.club_id)
    regular_claimed = character.starting_equipment_claimed
    regular_would_grant = would_grant(character, template)

    if not regular_claimed and regular_would_grant:
        return "regular"

    # Magic step open?
    if not magic_claim_done(character):
        return "magic"

    return None


class StartingItemsMarkError(Exception):
    """Raised when marking or undoing starting items fails due to state."""

    pass


def mark_starting_items_done(character, *, by):
    """Mark starting items as done by a club admin.

    Args:
        character: The character to mark.
        by: The User who is marking (must be a club admin for this character's club).

    Raises:
        PermissionDenied: If the user is not a club admin for this club.
        StartingItemsMarkError: If already marked.
    """
    if not is_club_admin(by, character.club):
        raise PermissionDenied

    with transaction.atomic():
        locked = character.__class__.objects.select_for_update().get(pk=character.pk)
        if locked.starting_items_marked_done_at:
            raise StartingItemsMarkError("Starting items are already marked done.")
        locked.starting_items_marked_done_by = by
        locked.starting_items_marked_done_at = timezone.now()
        locked.save(
            update_fields=["starting_items_marked_done_by", "starting_items_marked_done_at"]
        )

    # Update the passed instance
    character.starting_items_marked_done_by = by
    character.starting_items_marked_done_at = timezone.now()


def undo_starting_items_done(character, *, by):
    """Undo a previous mark of starting items done by a club admin.

    Args:
        character: The character to unmark.
        by: The User who is unmarking (must be a club admin for this character's club).

    Raises:
        PermissionDenied: If the user is not a club admin for this club.
        StartingItemsMarkError: If not marked done.
    """
    if not is_club_admin(by, character.club):
        raise PermissionDenied

    with transaction.atomic():
        locked = character.__class__.objects.select_for_update().get(pk=character.pk)
        if not locked.starting_items_marked_done_at:
            raise StartingItemsMarkError("Starting items are not marked done.")
        locked.starting_items_marked_done_by = None
        locked.starting_items_marked_done_at = None
        locked.save(
            update_fields=["starting_items_marked_done_by", "starting_items_marked_done_at"]
        )

    # Update the passed instance
    character.starting_items_marked_done_by = None
    character.starting_items_marked_done_at = None
