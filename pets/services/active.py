"""Activating and deactivating a character's active pet (P1)."""

from django.db import transaction

from pets.history import record_history
from pets.models import Pet


@transaction.atomic
def set_active(pet, actor):
    """Make ``pet`` the active pet of its character.

    Locks every owned pet of the character so concurrent activations cannot
    race. Deactivates the current active pet (if any and different) and
    activates ``pet``. Writes one history row per pet whose state changed.

    Calling ``set_active`` on an already-active pet changes nothing and writes
    nothing.
    """
    pets = list(
        Pet.objects.select_for_update().filter(character=pet.character, status=Pet.Status.OWNED)
    )
    old = next((p for p in pets if p.is_active), None)
    if old is not None and old.pk == pet.pk:
        return None
    changed = []
    if old is not None:
        old.is_active = False
        old.save(update_fields=["is_active"])
        record_history(old, "deactivated", actor)
        changed.append(old)
    pet.is_active = True
    pet.save(update_fields=["is_active"])
    record_history(pet, "activated", actor)
    changed.append(pet)
    return changed


@transaction.atomic
def clear_active(character, actor):
    """Clear the active pet of ``character`` ("No active pet").

    Locks every owned pet of the character. Deactivates the active one, if
    any, and writes one history row. Returns the deactivated pet or None.
    """
    pets = list(
        Pet.objects.select_for_update().filter(character=character, status=Pet.Status.OWNED)
    )
    old = next((p for p in pets if p.is_active), None)
    if old is None:
        return None
    old.is_active = False
    old.save(update_fields=["is_active"])
    record_history(old, "deactivated", actor)
    return old
