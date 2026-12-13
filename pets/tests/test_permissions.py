"""Tests for pet permissions (U272, U274, U275, U285)."""

import datetime

import pytest

from pets.models import Pet
from pets.permissions import can_manage_pets, can_view_pet, owner_can_act

pytestmark = [pytest.mark.django_db, pytest.mark.story("U272")]


# ---------------------------------------------------------------------------
# can_manage_pets
# ---------------------------------------------------------------------------


@pytest.mark.story("U274")
def test_can_manage_pets_gm_admin_superuser(club, game_master, club_admin, site_admin):
    for user in (game_master, club_admin, site_admin):
        assert can_manage_pets(user, club) is True


@pytest.mark.story("U274")
def test_can_manage_pets_player_and_outsider(club, player, other_club, other_player):
    assert can_manage_pets(player, club) is False
    assert can_manage_pets(other_player, club) is False


# ---------------------------------------------------------------------------
# owner_can_act  (owner-only, GMs use can_manage_pets)
# ---------------------------------------------------------------------------


def test_owner_can_act_on_living_character(club, player, character):
    """Owner can act on a living character with an owned pet (U275)."""
    pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@")
    assert owner_can_act(player, pet) is True


def test_owner_cannot_act_when_dead(club, player, character):
    """A dead owner cannot act (U285)."""
    character.died_on = datetime.date(2024, 1, 1)
    character.save()
    pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@")
    assert owner_can_act(player, pet) is False


def test_owner_cannot_act_when_archived(club, player, character):
    """An archived owner cannot act (U285)."""
    from django.utils import timezone

    character.archived_at = timezone.now()
    character.save()
    pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@")
    assert owner_can_act(player, pet) is False


def test_owner_cannot_act_when_pet_removed_or_sold(club, player, character):
    """Cannot act when the pet is removed or sold."""
    for status in ("removed", "sold"):
        pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@", status=status)
        assert owner_can_act(player, pet) is False


def test_non_owner_cannot_act(club, player, other_player, character):
    """A non-owner member of the same club cannot act."""
    pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@")
    assert owner_can_act(other_player, pet) is False


# ---------------------------------------------------------------------------
# can_view_pet
# ---------------------------------------------------------------------------


def test_can_view_pet_owner_and_gm(club, player, game_master, site_admin, character):
    """Owner, GM, and site admin can view a pet."""
    pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@")
    assert can_view_pet(player, pet) is True
    assert can_view_pet(game_master, pet) is True
    assert can_view_pet(site_admin, pet) is True


def test_can_view_pet_non_owner_refused(club, other_player, character):
    """A member of another club cannot view."""
    pet = Pet(character=character, name="Nibbles", kind="cat", symbol="@")
    assert can_view_pet(other_player, pet) is False
