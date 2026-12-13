"""Awarding and copying pets (stories U271, U272, U273)."""

from django.db import transaction

from pets.history import record_history
from pets.models import Pet
from player_characters.models import Character


class AwardError(Exception):
    """The pet cannot be awarded (for example the character is dead or archived)."""


def award_pet(*, club, character, data, actor, source=None):
    """Create and award a pet to ``character``.

    ``data`` is cleaned form data: name, kind, symbol, description, boon and
    ``value_cp``. ``source`` is the pet being copied, if any.

    The new pet is active only when the character has no active owned pet.
    Never copies shown_to_others, is_active, sale fields or history from the
    source.
    """
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        if locked.is_dead or locked.is_archived:
            raise AwardError("Dead or archived characters cannot get a pet.")
        has_active = Pet.objects.filter(
            character=locked, is_active=True, status=Pet.Status.OWNED
        ).exists()
        pet = Pet.objects.create(
            character=locked,
            name=data["name"],
            kind=data["kind"],
            symbol=data["symbol"],
            description=data.get("description", ""),
            boon=data.get("boon", ""),
            value_cp=data.get("value_cp", 0),
            is_active=not has_active,
            shown_to_others=False,
            status=Pet.Status.OWNED,
        )
        new = {
            "name": pet.name,
            "kind": pet.kind,
            "symbol": pet.symbol,
            "description": pet.description,
            "boon": pet.boon,
            "value_cp": pet.value_cp,
            "character": locked.id,
        }
        if source is None:
            record_history(pet, "awarded", actor, new=new)
        else:
            new["source_pet_id"] = source.pk
            record_history(pet, "copied", actor, new=new)
    return pet
