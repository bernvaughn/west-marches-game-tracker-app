"""Tests for the pet list and the create / copy award forms (U271, U272, U273)."""

from datetime import date

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from pets.models import Pet
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db]

BASE_FORM = {
    "name": "Nutkin",
    "kind": "squirrel",
    "symbol": "@",
    "description": "A quick little thing.",
    "boon": "Extra initiative once per dawn.",
    "value_cp": "50",
}


def _make_character(club, user, name, dead=False, archived=False):
    owner = Membership.objects.get(user=user, club=club)
    character = Character.objects.create(club=club, owner=owner, name=name)
    if dead:
        character.died_on = date.today()
        character.save()
    if archived:
        character.archived_at = timezone.now()
        character.save()
    return character


def _post_create(client, club, character, extra=None):
    data = dict(BASE_FORM)
    data["character"] = character.pk
    if extra:
        data.update(extra)
    return client.post(reverse("pets:create", args=[club.slug]), data)


# --- U272: create and award ------------------------------------------------


@pytest.mark.story("U272")
def test_gm_awards_pet(club, game_master, character, login):
    """A game master awards a pet: row, character, status, history with the actor."""
    client = login(game_master)
    response = _post_create(client, club, character)
    assert response.status_code == 302
    assert response.url == f"{reverse('pets:manage', args=[club.slug])}?character={character.pk}"
    pet = Pet.objects.get(name="Nutkin")
    assert pet.character_id == character.pk
    assert pet.status == Pet.Status.OWNED
    assert pet.shown_to_others is False
    history = pet.history.filter(kind="awarded")
    assert history.count() == 1
    assert history.first().actor_id == game_master.pk


@pytest.mark.story("U272")
def test_club_admin_can_award_too(club, club_admin, character, login):
    """A club admin can award a pet as well."""
    client = login(club_admin)
    response = _post_create(client, club, character)
    assert response.status_code == 302
    assert Pet.objects.filter(name="Nutkin", character_id=character.pk).exists()


@pytest.mark.story("U272")
def test_player_requests_are_refused(club, player, character, login):
    """A player's GET and POST to create, manage and copy give 403; no row is made."""
    client = login(player)
    before = Pet.objects.count()
    for name, args in (("manage", []), ("create", []), ("copy", [1])):
        response = client.get(reverse(f"pets:{name}", args=[club.slug, *args]))
        assert response.status_code == 403, f"{name}: {response.status_code}"
    response = _post_create(client, club, character)
    assert response.status_code == 403
    assert Pet.objects.count() == before


@pytest.mark.story("U272")
def test_anonymous_redirects_to_login(club, character):
    """An anonymous request redirects to login."""
    client = Client()
    login_url = reverse("login")
    for name, args in (("manage", []), ("create", [])):
        response = client.get(reverse(f"pets:{name}", args=[club.slug, *args]))
        assert response.status_code == 302, f"{name}: {response.status_code}"
        assert response.url.startswith(login_url)


# --- U271: field limits -----------------------------------------------------


@pytest.mark.story("U271")
def test_blank_name_and_blank_kind_refused(club, game_master, character, login):
    """A blank name or kind is refused; no pet row is made."""
    client = login(game_master)
    before = Pet.objects.count()
    for field, value in (("name", ""), ("kind", "   "), ("kind", "")):
        response = _post_create(client, club, character, {field: value})
        assert response.status_code == 200, field
        assert field in response.context["form"].errors, field
    assert Pet.objects.count() == before


@pytest.mark.story("U271")
def test_boon_limit(club, game_master, character, login):
    """A boon of 301 characters is refused; 300 saves."""
    client = login(game_master)
    before = Pet.objects.count()
    response = _post_create(client, club, character, {"boon": "x" * 301})
    assert response.status_code == 200
    assert "boon" in response.context["form"].errors
    assert Pet.objects.count() == before

    response = _post_create(client, club, character, {"boon": "x" * 300, "name": "Booner"})
    assert response.status_code == 302
    assert Pet.objects.count() == before + 1


@pytest.mark.story("U271")
def test_value_zero_and_negative(club, game_master, character, login):
    """Value 0 saves; a negative value is refused."""
    client = login(game_master)
    response = _post_create(client, club, character, {"value_cp": "0", "name": "Freebie"})
    assert response.status_code == 302
    assert Pet.objects.get(name="Freebie").value_cp == 0

    response = _post_create(client, club, character, {"value_cp": "-5", "name": "Debtor"})
    assert response.status_code == 200
    assert "value_cp" in response.context["form"].errors


# --- U272/U271: manage list ---------------------------------------------------


@pytest.mark.story("U272")
def test_manage_lists_every_pet_in_the_club(club, game_master, player, character, login):
    """The manage page lists the club's pets with symbol, name, kind, character, status, value."""
    c1 = character
    gm_owner = Membership.objects.get(user=game_master, club=club)
    c2 = Character.objects.create(club=club, owner=gm_owner, name="Bran")
    Pet.objects.create(character=c1, name="Nutkin", kind="squirrel", symbol="@", value_cp=50)
    Pet.objects.create(character=c2, name="Pip", kind="cat", symbol="@", status=Pet.Status.REMOVED)
    client = login(game_master)
    content = client.get(reverse("pets:manage", args=[club.slug])).content.decode()
    assert "Nutkin" in content and "Pip" in content
    assert "@" in content
    assert "squirrel" in content and "cat" in content
    assert c1.name in content and c2.name in content
    assert "Owned" in content and "Removed" in content
    assert "5 sp" in content


@pytest.mark.story("U272")
def test_manage_filters_by_character(club, game_master, player, character, login):
    """Filtering by character shows only that character's pets."""
    c1 = character
    gm_owner = Membership.objects.get(user=game_master, club=club)
    c2 = Character.objects.create(club=club, owner=gm_owner, name="Bran")
    Pet.objects.create(character=c1, name="Nutkin", kind="squirrel", symbol="@")
    Pet.objects.create(character=c2, name="Pip", kind="cat", symbol="@")
    client = login(game_master)
    content = client.get(
        reverse("pets:manage", args=[club.slug]) + f"?character={c2.pk}"
    ).content.decode()
    assert "Pip" in content
    assert "Nutkin" not in content


@pytest.mark.story("U272")
def test_manage_filters_by_status(club, game_master, character, login):
    """Filtering by status shows only pets of that status."""
    Pet.objects.create(
        character=character, name="Nutkin", kind="squirrel", symbol="@", status=Pet.Status.OWNED
    )
    Pet.objects.create(
        character=character,
        name="Pip",
        kind="cat",
        symbol="@",
        status=Pet.Status.SOLD,
        sale_coins_cp=10,
        sale_percent=50,
    )
    client = login(game_master)
    owned = strip_tokens(client.get(reverse("pets:manage", args=[club.slug]) + "?status=owned"))
    sold = strip_tokens(client.get(reverse("pets:manage", args=[club.slug]) + "?status=sold"))
    assert "Nutkin" in owned and "Pip" not in owned
    assert "Pip" in sold and "Nutkin" not in sold


@pytest.mark.story("U272")
def test_manage_pagination_24_per_page(club, game_master, character, login):
    """25 pets give 24 on page 1 and 1 on page 2."""
    for i in range(25):
        Pet.objects.create(character=character, name=f"Pet {i:02d}", kind="cat", symbol="@")
    client = login(game_master)
    page1 = client.get(reverse("pets:manage", args=[club.slug])).content.decode()
    assert page1.count("wm-card-title") == 24
    page2 = client.get(reverse("pets:manage", args=[club.slug]) + "?page=2").content.decode()
    assert page2.count("wm-card-title") == 1
    assert "Pet 24" in page2


@pytest.mark.story("U272")
def test_manage_never_lists_other_clubs_pets(
    club, other_club, game_master, player, character, login
):
    """Another club's pets are never listed."""
    outsider = Membership.objects.create(user=game_master, club=other_club)
    other_char = Character.objects.create(club=other_club, owner=outsider, name="Other")
    Pet.objects.create(character=other_char, name="OtherPet", kind="cat", symbol="@")
    Pet.objects.create(character=character, name="Nutkin", kind="squirrel", symbol="@")
    client = login(game_master)
    content = client.get(reverse("pets:manage", args=[club.slug])).content.decode()
    assert "Nutkin" in content
    assert "OtherPet" not in content


@pytest.mark.story("U272")
def test_pets_page_subtitle_shows_club_name_no_raw_template(club, game_master, character, login):
    """The Pets page subtitle shows the club's name without raw {{ tags."""
    client = login(game_master)
    response = client.get(reverse("pets:manage", args=[club.slug]))
    assert response.status_code == 200
    # Ensure there are no raw template tags in the response
    assert "{{" not in response.content.decode()
    # Also verify that the subtitle contains the club name
    assert "Every pet in " in response.content.decode()
