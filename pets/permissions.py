"""Permissions for pets.

``can_manage_pets`` covers GMs, club admins and site admins. It is the only
path that bypasses the dead-and-archived check, so ``owner_can_act`` stays
owner-only by design.
"""

from accounts.permissions import can_see_gm_details
from pets.models import Pet


class SaleRefused(Exception):
    """Raised when a pet cannot be sold (e.g., already sold, dead owner)."""


def _owning_membership(user, pet):
    """Return the user's membership when they own the pet's character, else None."""
    if not user.is_authenticated:
        return None
    club = pet.character.club
    membership = club.memberships.filter(user=user).first()
    if membership is None or membership.id != pet.character.owner_id:
        return None
    return membership


def can_manage_pets(user, club):
    """True for game masters, club admins, and site admins of ``club``."""
    return can_see_gm_details(user, club)


def owner_can_act(user, pet):
    """True only when the user owns the pet's character.

    The character must not be dead or archived and the pet must be owned.
    This is owner-only: GMs go through :func:`can_manage_pets` instead.
    """
    if _owning_membership(user, pet) is None:
        return False
    if pet.character.is_dead or pet.character.is_archived:
        return False
    return pet.status == Pet.Status.OWNED


def can_view_pet(user, pet):
    """True for the owner, or for a GM / club admin / site admin."""
    if _owning_membership(user, pet) is not None:
        return True
    return can_manage_pets(user, pet.character.club)
