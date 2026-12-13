"""Service functions for the pets app."""

from django.db import transaction
from django.core.exceptions import ValidationError

from ..models import Pet, PetHistory
from ..permissions import AwardError


def award_pet(*, club, character, data, actor, source=None):
    """
    Award a new pet to a character or copy an existing pet.

    Args:
        club: The club instance.
        character: The Character instance to receive the pet.
        data: Form data dict with fields: name, kind, symbol, description, boon, value_cp.
        actor: The user who is awarding the pet.
        source: Optional Pet instance to copy from.

    Returns:
        The created Pet instance.

    Raises:
        AwardError: If the character is dead or archived.
    """
    if not character.is_living:
        raise AwardError("Cannot award a pet to a dead character.")

    if character.is_archived:
        raise AwardError("Cannot award a pet to an archived character.")

    with transaction.atomic():
        # Re-check under transaction for race conditions
        character.refresh_from_db(fields=["is_living", "is_archived"])
        if character.is_dead:
            raise AwardError("Cannot award a pet to a dead character.")
        if character.is_archived:
            raise AwardError("Cannot award a pet to an archived character.")

        # Create the new pet
        pet = Pet.objects.create(
            character=character,
            name=data["name"].strip(),
            kind=data["kind"].strip(),
            symbol=data["symbol"].strip(),
            description=data["description"].strip(),
            boon=data["boon"].strip(),
            value_cp=data["value_cp"],
            is_active=not character.has_active_pet(),
            status=Pet.Status.OWNED,
        )

        # Record history
        old_values = {
            "name": pet.name,
            "kind": pet.kind,
            "symbol": pet.symbol,
            "description": pet.description,
            "boon": pet.boon,
            "value_cp": pet.value_cp,
        }
        new_values = {
            "name": pet.name,
            "kind": pet.kind,
            "symbol": pet.symbol,
            "description": pet.description,
            "boon": pet.boon,
            "value_cp": pet.value_cp,
        }
        if pet.is_active:
            new_values["is_active"] = True

        PetHistory.objects.create(
            pet=pet,
            kind="awarded",
            actor=actor,
            old_value=old_values,
            new_value=new_values,
        )

        return pet