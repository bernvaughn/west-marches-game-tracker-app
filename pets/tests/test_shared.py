"""Tests for the shared view of shown pets (story U280)."""

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from pets.models import Pet
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U280")]


def _url(club):
    return reverse("pets:shared", args=[club.slug])


def _make_character(club, user, name):
    owner = Membership.objects.get(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


def _make_pet(character, name, **kw):
    defaults = dict(name=name, kind="cat", symbol="@", shown_to_others=True)
    defaults.update(kw)
    return Pet.objects.create(character=character, **defaults)


def test_three_shown_pets_list_sorted_with_owner_names(club, player, other_player, login):
    """Three shown pets of two characters list, sorted by name, with owner names."""
    aria = _make_character(club, player, "Aria")
    bran = _make_character(club, other_player, "Bran")
    _make_pet(aria, "Nibbles")
    _make_pet(aria, "Apple")
    _make_pet(bran, "Zippy")

    client = login(player)
    response = client.get(_url(club))
    assert response.status_code == 200

    content = response.content.decode()
    assert content.index("Apple") < content.index("Nibbles") < content.index("Zippy")
    assert "Aria" in content
    assert "Bran" in content


def test_unshown_pet_absent(club, player, login):
    """A pet that is not shown does not list."""
    aria = _make_character(club, player, "Aria")
    _make_pet(aria, "Shown", shown_to_others=True)
    _make_pet(aria, "Hidden", shown_to_others=False)

    client = login(player)
    content = client.get(_url(club)).content.decode()
    assert "Shown" in content
    assert "Hidden" not in content


def test_value_never_shown(club, player, login):
    """The page never shows a pet's value."""
    aria = _make_character(club, player, "Aria")
    _make_pet(aria, "Nibbles", value_cp=123456)

    client = login(player)
    content = strip_tokens(client.get(_url(club)))
    assert "Nibbles" in content
    assert "123456" not in content
    assert "cp" not in content


def test_archived_removed_sold_pets_absent(club, player, login):
    """Archived character's pet, removed pet and sold pet do not list."""
    aria = _make_character(club, player, "Aria")
    _make_pet(aria, "Shown", shown_to_others=True)

    archived = _make_character(club, player, "Archived")
    archived.archived_at = timezone.now()
    archived.save()
    _make_pet(archived, "ArchivedPet", shown_to_others=True)

    _make_pet(aria, "RemovedPet", status=Pet.Status.REMOVED, shown_to_others=True)
    _make_pet(
        aria,
        "SoldPet",
        status=Pet.Status.SOLD,
        shown_to_others=True,
        sale_coins_cp=10,
        sale_percent=50,
    )

    client = login(player)
    content = client.get(_url(club)).content.decode()
    assert "Shown" in content
    assert "ArchivedPet" not in content
    assert "RemovedPet" not in content
    assert "SoldPet" not in content


def test_dead_character_pet_lists_with_died_badge(club, player, login, club_local_date_only):
    """A dead character's pet lists with the Died badge and date."""
    aria = _make_character(club, player, "Aria")
    aria.died_on = timezone.now().date()
    aria.save()
    _make_pet(aria, "Nibbles", shown_to_others=True)

    client = login(player)
    content = client.get(_url(club)).content.decode()
    assert "Nibbles" in content
    assert "Died" in content
    assert club_local_date_only(aria.died_on) in content


def test_other_clubs_pet_never_lists(club, other_club, player, login):
    """Another club's shown pet never lists."""
    outsider = User.objects.create_user(
        "outsider@example.com", password="pw", display_name="Outsider"
    )
    Membership.objects.create(user=outsider, club=other_club)
    other_owner = Membership.objects.get(user=outsider, club=other_club)
    other_char = Character.objects.create(club=other_club, owner=other_owner, name="Other")
    _make_pet(other_char, "OtherPet", shown_to_others=True)

    aria = _make_character(club, player, "Aria")
    _make_pet(aria, "Nibbles", shown_to_others=True)

    client = login(player)
    content = client.get(_url(club)).content.decode()
    assert "Nibbles" in content
    assert "OtherPet" not in content


def test_non_member_and_anonymous(club, player, login):
    """A non-member is refused; an anonymous user is redirected to login."""
    outsider = User.objects.create_user(
        "outsider@example.com", password="pw", display_name="Outsider"
    )
    client = login(outsider)
    response = client.get(_url(club))
    assert response.status_code in (403, 404), response.status_code

    anonymous = Client()
    response = anonymous.get(_url(club))
    assert response.status_code == 302


def test_pagination_24_per_page(club, player, login):
    """25 pets give 24 on page 1 and 1 on page 2."""
    aria = _make_character(club, player, "Aria")
    for i in range(25):
        _make_pet(aria, f"Pet {i:02d}", shown_to_others=True)

    client = login(player)
    page1 = client.get(_url(club)).content.decode()
    assert page1.count("wm-card-title") == 24

    page2 = client.get(_url(club) + "?page=2").content.decode()
    assert page2.count("wm-card-title") == 1
    assert "Pet 24" in page2


def test_feature_off_shows_turned_off(club, player, login, club_features_off):
    """With the pets feature off, the page shows the turned off response."""
    club_features_off(club, "pets")
    client = login(player)
    response = client.get(_url(club))
    assert response.status_code == 404
    assert "turned off" in response.content.decode().lower()
