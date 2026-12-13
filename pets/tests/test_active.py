"""Service tests for activating and deactivating a pet (U276, U285)."""

import pytest

from pets.models import Pet, PetHistory
from pets.services.active import clear_active, set_active

pytestmark = [pytest.mark.django_db, pytest.mark.story("U276")]


def _make_pet(character, name, active=False):
    return Pet.objects.create(
        character=character, name=name, kind="cat", symbol="@", is_active=active
    )


def test_set_active_activates_pet_and_writes_history(club, player, character):
    """Activating a pet writes one ACTIVATED history row (U276)."""
    pet = _make_pet(character, "Nibbles")
    set_active(pet, player)
    pet.refresh_from_db()
    assert pet.is_active is True

    rows = PetHistory.objects.filter(pet=pet).order_by("created")
    assert [r.kind for r in rows] == ["activated"]
    assert rows[0].actor_id == player.pk


def test_set_active_on_already_active_writes_nothing(club, player, character):
    """Calling set_active on an already active pet writes nothing (U276)."""
    pet = _make_pet(character, "Nibbles", active=True)
    before = PetHistory.objects.count()
    set_active(pet, player)
    assert PetHistory.objects.count() == before
    pet.refresh_from_db()
    assert pet.is_active is True


def test_switching_active_deactivates_old_and_writes_two_rows(club, player, character):
    """Switching the active pet deactivates the old one and writes one row per pet (U276)."""
    old_pet = _make_pet(character, "Old", active=True)
    new_pet = _make_pet(character, "New")

    set_active(new_pet, player)

    old_pet.refresh_from_db()
    new_pet.refresh_from_db()
    assert old_pet.is_active is False
    assert new_pet.is_active is True

    rows = PetHistory.objects.order_by("created")
    assert [r.kind for r in rows] == ["deactivated", "activated"]
    assert rows[0].pet_id == old_pet.pk
    assert rows[0].actor_id == player.pk
    assert rows[1].pet_id == new_pet.pk
    assert rows[1].actor_id == player.pk


def test_only_one_active_owned_pet_per_character(club, player, character):
    """The partial unique constraint keeps a single active owned pet (U276)."""
    _make_pet(character, "One", active=True)
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Pet.objects.create(
                character=character, name="Two", kind="cat", symbol="@", is_active=True
            )


def test_clear_active_deactivates_and_writes_history(club, player, character):
    """Clearing the active pet writes one DEACTIVATED row (U276)."""
    pet = _make_pet(character, "Nibbles", active=True)
    clear_active(character, player)
    pet.refresh_from_db()
    assert pet.is_active is False

    rows = PetHistory.objects.filter(pet=pet).order_by("created")
    assert [r.kind for r in rows] == ["deactivated"]
    assert rows[0].actor_id == player.pk


def test_clear_active_with_no_active_writes_nothing(club, player, character):
    """Clearing when nothing is active writes nothing (U276)."""
    _make_pet(character, "Nibbles")
    before = PetHistory.objects.count()
    clear_active(character, player)
    assert PetHistory.objects.count() == before
