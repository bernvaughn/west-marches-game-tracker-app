"""Service functions for editing and removing pets."""

from django.core.exceptions import ValidationError
from django.db import transaction

from pets.models import Pet
from pets.permissions import can_manage_pets, owner_can_act


def edit_pet(pet, form, actor):
    """
    Edit a pet using a Django form.

    Args:
        pet: The Pet instance to edit.
        form: A PetFieldsForm instance bound to the pet.
        actor: The user performing the edit.

    Returns:
        None if no changes were made, otherwise the saved Pet instance.
    """
    if not can_manage_pets(actor, pet.character.club):
        raise ValidationError("You do not have permission to edit this pet.")
    if not owner_can_act(actor, pet):
        raise ValidationError("You cannot edit a pet you don't own (character).")

    # Check if any fields changed
    changed_fields = form.changed_data
    if not changed_fields:
        return None

    # Save the pet instance
    with transaction.atomic():
        pet.save(update_fields=changed_fields)

        # Record a single history entry with only the changed fields
        for field in changed_fields:
            old_value = form.initial.get(field)
            new_value = form.cleaned_data.get(field)
            # For value_cp, ensure it's an int
            if field == "value_cp":
                old_value = int(old_value) if old_value else 0
                new_value = int(new_value) if new_value else 0

            from pets.history import record_history

            record_history(
                pet,
                kind="edited",
                actor=actor,
                old={field: old_value},
                new={field: new_value},
            )
        return pet


def remove_pet(pet, actor):
    """
    Mark a pet as removed.

    Args:
        pet: The Pet instance to remove.
        actor: The user performing the removal.

    Returns:
        None
    """
    if not can_manage_pets(actor, pet.character.club):
        raise ValidationError("You do not have permission to remove this pet.")
    if not owner_can_act(actor, pet):
        raise ValidationError("You cannot remove a pet you don't own (character).")

    from pets.history import record_history

    with transaction.atomic():
        # Record history before changing status
        record_history(
            pet,
            kind="removed",
            actor=actor,
            old={"status": pet.status, "is_active": pet.is_active},
            new={"status": "removed"},
        )
        # Update pet state
        pet.status = Pet.Status.REMOVED
        pet.is_active = False
        pet.shown_to_others = False
        pet.save()
