"""Service functions for reassigning pets."""

from django.core.exceptions import ValidationError
from django.db import transaction

from pets.models import Pet
from pets.permissions import can_manage_pets


def reassign_candidates(pet):
    """
    Return a queryset of characters that can be the new owner of ``pet``.

    Criteria:
        - Same club as the pet's current character.
        - Living (not dead).
        - Not archived.
        - Not the same character as the pet's current owner.
    """
    return (
        pet.character.club.characters.filter(died_on__isnull=True, archived_at__isnull=True)
        .exclude(owner__deactivated_at__isnull=False)
        .exclude(pk=pet.character_id)
        .order_by("name")
        .select_related("owner__user")
    )


def reassign_pet(pet, new_character, actor):
    """
    Reassign a pet to a new character.

    Args:
        pet: The Pet instance to reassign.
        new_character: The Character instance to which the pet will be reassigned.
        actor: The user performing the reassignment.

    Raises:
        ValidationError: If the pet is not owned, the target character is invalid,
            or the pet's club differs from the target's club.
    """
    if not can_manage_pets(actor, pet.character.club):
        raise ValidationError("You do not have permission to reassign this pet.")
    if pet.character.club_id != new_character.club_id:
        raise ValidationError("The new character must belong to the same club.")
    if not pet.status == Pet.Status.OWNED:
        raise ValidationError("Only owned pets can be reassigned.")

    # Lock the pet row first
    with transaction.atomic():
        # Re-check ownership after acquiring the lock
        pet = Pet.objects.select_for_update().get(pk=pet.pk)
        if pet.status != Pet.Status.OWNED:
            raise ValidationError("Pet is not owned and cannot be reassigned.")

        # Validate the target character
        if new_character.died_on is not None:
            raise ValidationError("Cannot reassign to a dead character.")
        if new_character.archived_at is not None:
            raise ValidationError("Cannot reassign to an archived character.")
        if new_character.club_id != pet.character.club_id:
            raise ValidationError("The new character must be in the same club.")
        if new_character == pet.character:
            raise ValidationError("Cannot reassign a pet to its current owner.")

        # Update pet
        pet.character = new_character
        pet.is_active = False
        pet.shown_to_others = False
        pet.save()

        # Record history entry
        from pets.history import record_history

        record_history(
            pet,
            kind="reassigned",
            actor=actor,
            old={"character_id": pet.character_id, "character": pet.character.name},
            new={
                "character_id": new_character.id,
                "character": new_character.name,
            },
        )
