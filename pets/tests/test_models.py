"""Tests for Pet and PetHistory models and Club.pet_sale_percent (U271, U276, U282)."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from ledger.models import AppendOnlyError
from pets.history import record_history
from pets.models import Pet
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U271")]


def test_one_active_owned_pet_per_character(club, character):
    """The DB allows only one active owned pet per character (U276)."""
    Pet.objects.create(
        character=character,
        name="Nibbles",
        kind="cat",
        symbol="@",
        is_active=True,
        status="owned",
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Pet.objects.create(
                character=character,
                name="Mittens",
                kind="cat",
                symbol="@",
                is_active=True,
                status="owned",
            )


def test_two_inactive_pets_fine(club, character):
    """Two inactive pets on one character are fine (U276)."""
    Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@", is_active=False)
    Pet.objects.create(character=character, name="Mittens", kind="cat", symbol="@", is_active=False)


def test_active_pet_on_another_character_fine(club, player, character):
    """An active pet on another character is fine (U276)."""
    from accounts.models import Membership

    owner = Membership.objects.get(user=player, club=club)
    other = Character.objects.create(club=club, owner=owner, name="Borin")
    Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@", is_active=True)
    Pet.objects.create(character=other, name="Mittens", kind="cat", symbol="@", is_active=True)


def test_removed_pet_cannot_be_active(club, character):
    """A removed pet cannot be is_active (check constraint)."""
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Pet.objects.create(
                character=character,
                name="Nibbles",
                kind="cat",
                symbol="@",
                is_active=True,
                status="removed",
            )


def test_sold_pet_cannot_be_active(club, character):
    """A sold pet cannot be is_active (check constraint)."""
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Pet.objects.create(
                character=character,
                name="Nibbles",
                kind="cat",
                symbol="@",
                is_active=True,
                status="sold",
            )


def test_sold_needs_sale_fields(club, character):
    """A sold pet must have sale fields set together (check constraint)."""
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Pet.objects.create(
                character=character,
                name="Nibbles",
                kind="cat",
                symbol="@",
                status="sold",
            )


def test_value_zero_saves(club, character):
    """value_cp 0 saves (U271)."""
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=0
    )
    assert pet.value_cp == 0


def test_negative_value_refused(club, character):
    """Negative value_cp is refused (U271)."""
    pet = Pet(
        character=character,
        name="Nibbles",
        kind="cat",
        symbol="@",
        value_cp=-5,
    )
    with pytest.raises(ValidationError):
        pet.full_clean()


def test_full_clean_refuses_blank_values(club, character):
    """full_clean refuses blank name, kind, symbol, long boon (U271)."""
    pet = Pet(
        character=character,
        name="   ",
        kind="",
        symbol="",
        boon="x" * 301,
    )
    with pytest.raises(ValidationError) as exc:
        pet.full_clean()
    assert "name" in exc.value.message_dict
    assert "kind" in exc.value.message_dict
    assert "symbol" in exc.value.message_dict
    assert "boon" in exc.value.message_dict


def test_full_clean_refuses_long_name(club, character):
    """An 81-char name is refused (U271)."""
    pet = Pet(
        character=character,
        name="x" * 81,
        kind="cat",
        symbol="@",
    )
    with pytest.raises(ValidationError):
        pet.full_clean()


def test_two_pets_same_name_and_kind_save(club, character):
    """Two pets with the same name and kind save (U271)."""
    Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@")
    Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@")


def test_club_pet_sale_percent_default_and_limits(club):
    """Club.pet_sale_percent defaults to 50; 0 and 100 pass, 101 and -1 refused (U282)."""
    assert club.pet_sale_percent == 50

    for value in (0, 100):
        club.pet_sale_percent = value
        club.full_clean()  # should not raise

    for value in (101, -1):
        club.pet_sale_percent = value
        with pytest.raises(ValidationError):
            club.full_clean()


def test_pet_history_cannot_be_updated_or_deleted(club, character):
    """PetHistory rows cannot be updated or deleted (AppendOnly, U286)."""
    pet = Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@")
    history = record_history(pet, "awarded", None)
    with pytest.raises(AppendOnlyError):
        history.save()
    with pytest.raises(AppendOnlyError):
        history.delete()


def test_record_history_rejects_unknown_kind(club, character):
    """record_history raises ValueError for an unknown kind (U286)."""
    pet = Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@")
    with pytest.raises(ValueError):
        record_history(pet, "not_a_kind", None)


def test_record_history_stores_old_and_new_json(club, character, player):
    """record_history stores old and new JSON (U286)."""
    from django.contrib.auth import get_user_model

    pet = Pet.objects.create(character=character, name="Nibbles", kind="cat", symbol="@")
    user = get_user_model().objects.create_user("hist@example.com", password="pw")
    history = record_history(
        pet,
        "renamed",
        user,
        old={"name": "Nibbles"},
        new={"name": "Mittens"},
    )
    assert history.kind == "renamed"
    assert history.actor_id == user.pk
    assert history.old_value == {"name": "Nibbles"}
    assert history.new_value == {"name": "Mittens"}
