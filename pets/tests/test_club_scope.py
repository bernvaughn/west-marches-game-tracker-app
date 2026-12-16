"""Pet pages stay inside the current club."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from pets.models import Pet
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U405")]


def _pet(character, name="Nibbles"):
    return Pet.objects.create(character=character, name=name, kind="cat", symbol="@")


@pytest.fixture
def other_character(club, other_player):
    owner = Membership.objects.get(user=other_player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Borin")


@pytest.fixture
def foreign_pet(other_club, game_master):
    owner = Membership.objects.create(user=game_master, club=other_club, is_game_master=True)
    return _pet(Character.objects.create(club=other_club, owner=owner, name="Zed"), "Foreign")


def _corral(club, client, character):
    return client.get(reverse("pets:corral", args=[club.slug]), {"character": character.pk})


def test_player_without_character_cannot_view_other_corral(club, player, other_character, login):
    _pet(other_character, "Secretpet")
    response = _corral(club, login(player), other_character)
    assert b"Pick a character." in response.content
    assert b"Secretpet" not in response.content


def test_club_admin_without_character_cannot_view_other_corral(
    club, club_admin, other_character, login
):
    _pet(other_character, "Secretpet")
    response = _corral(club, login(club_admin), other_character)
    assert b"Secretpet" not in response.content


def test_player_with_character_sees_only_own_corral(
    club, player, character, other_character, login
):
    _pet(character, "Minepet")
    _pet(other_character, "Secretpet")
    response = _corral(club, login(player), other_character)
    assert b"Minepet" in response.content
    assert b"Secretpet" not in response.content


@pytest.mark.parametrize("who", ["game_master", "site_admin"])
def test_gm_and_site_admin_view_other_corral(club, who, other_character, login, request):
    user = request.getfixturevalue(who)
    _pet(other_character, "Secretpet")
    response = _corral(club, login(user), other_character)
    assert b"Secretpet" in response.content
    assert b"You are viewing another character" in response.content


@pytest.mark.parametrize("name", ["detail", "edit", "remove", "reassign"])
def test_cross_club_pet_is_404(club, game_master, foreign_pet, login, name):
    client = login(game_master)
    url = reverse(f"pets:{name}", args=[club.slug, foreign_pet.pk])
    assert client.get(url).status_code == 404
    if name != "detail":
        assert client.post(url, {"character_id": "1", "name": "X"}).status_code == 404
    foreign_pet.refresh_from_db()
    assert foreign_pet.name == "Foreign"
    assert foreign_pet.status == Pet.Status.OWNED


def test_reassign_to_foreign_character_is_404(club, game_master, character, foreign_pet, login):
    pet = _pet(character)
    url = reverse("pets:reassign", args=[club.slug, pet.pk])
    response = login(game_master).post(url, {"character_id": foreign_pet.character_id})
    assert response.status_code == 404
    pet.refresh_from_db()
    assert pet.character_id == character.pk


def test_reassign_non_numeric_id_is_refused(club, game_master, character, login):
    pet = _pet(character)
    url = reverse("pets:reassign", args=[club.slug, pet.pk])
    response = login(game_master).post(url, {"character_id": "abc"}, follow=True)
    assert response.status_code == 200
    assert b"No character selected." in response.content
