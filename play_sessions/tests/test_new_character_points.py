"""Starting downtime points for a new character."""

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.features import set_feature
from accounts.models import Club, Membership, User
from downtime.models import DowntimePointEntry
from downtime.services import balance
from play_sessions.models import SessionSettings
from play_sessions.new_character_points import grant_new_character_points
from player_characters.models import Character
from player_characters.tests.test_guided_character import post_step2

pytestmark = [pytest.mark.django_db, pytest.mark.story("U919")]


@pytest.fixture
def club(db):
    return Club.objects.create(name="Starting points", slug="starting-points")


@pytest.fixture
def player(client, club):
    user = User.objects.create_user(email="start-player@example.com")
    client.force_login(user)
    return Membership.objects.create(club=club, user=user)


def make_character(club, owner, name="Aria"):
    return Character.objects.create(club=club, owner=owner, name=name)


def set_amount(club, amount):
    SessionSettings.objects.update_or_create(club=club, defaults={"new_character_points": amount})


def test_grants_two_with_no_settings_row(club, player):
    SessionSettings.objects.filter(club=club).delete()
    character = make_character(club, player)
    grant_new_character_points(character, player.user)
    entry = DowntimePointEntry.objects.get(character=character)
    assert entry.delta == 2
    assert entry.note == "Starting downtime points"
    assert entry.source == f"new_character:{character.pk}"


def test_grants_saved_amount_once(club, player):
    set_amount(club, 5)
    character = make_character(club, player)
    grant_new_character_points(character, player.user)
    grant_new_character_points(character, player.user)
    assert DowntimePointEntry.objects.filter(character=character).count() == 1
    assert balance(character) == 5


def test_nothing_when_amount_is_zero(club, player):
    set_amount(club, 0)
    character = make_character(club, player)
    grant_new_character_points(character, player.user)
    assert balance(character) == 0


def test_nothing_when_downtime_is_off(club, player):
    set_feature(club, "downtime", False)
    character = make_character(club, player)
    grant_new_character_points(character, player.user)
    assert not DowntimePointEntry.objects.filter(character=character).exists()


@override_settings(DEMO_MODE=True)
def test_nothing_in_demo_mode(club, player):
    character = make_character(club, player)
    grant_new_character_points(character, player.user)
    assert not DowntimePointEntry.objects.filter(character=character).exists()


def test_direct_create_has_no_points(club, player):
    assert balance(make_character(club, player)) == 0


def test_settings_page_validates_and_saves(client, player):
    player.is_club_admin = True
    player.save(update_fields=["is_club_admin"])
    url = reverse("play_sessions:settings", args=[player.club.slug])
    response = client.get(url)
    assert response.context["form"]["new_character_points"].value() == 2
    for invalid in ("-1", "11"):
        response = client.post(url, {"award_points": "0", "new_character_points": invalid})
        assert "new_character_points" in response.context["form"].errors
    response = client.post(url, {"award_points": "0", "new_character_points": "7"})
    assert response.status_code == 302
    assert SessionSettings.objects.get(club=player.club).new_character_points == 7
    assert client.post(url, {"award_points": "2"}).status_code == 302
    assert SessionSettings.objects.get(club=player.club).new_character_points == 7


def test_full_form_gives_points(client, player):
    client.post(reverse("characters:create", args=[player.club.slug]), {"name": "Full"})
    assert balance(Character.objects.get(club=player.club, name="Full")) == 2


def test_guided_step_gives_points(client, club, player):
    post_step2(client, club, name="Guided")
    assert balance(Character.objects.get(club=club, name="Guided")) == 2
