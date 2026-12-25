"""Dismiss all notices on the dashboard and the character sheet (U1310-U1313)."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Club, Membership
from player_characters.models import Character
from player_items.models import PlayerNotice

pytestmark = pytest.mark.django_db


def make_notice(club, membership, character=None, text="Notice."):
    return PlayerNotice.objects.create(
        membership=membership,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.GENERIC,
        text=text,
    )


def open_count(membership):
    return PlayerNotice.objects.filter(membership=membership, dismissed_at__isnull=True).count()


def url(club):
    return reverse("player_items:dismiss_all_notices", args=[club.slug])


def sheet_url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


@pytest.fixture
def owner(club, player):
    return club.memberships.get(user=player)


@pytest.mark.story("U1310")
def test_dismiss_all_clears_member_notices_only(
    club, login, player, other_player, owner, character
):
    other = club.memberships.get(user=other_player)
    other_club = Club.objects.create(name="Club B", slug="club-b")
    make_notice(club, owner, character)
    make_notice(club, owner, None)
    elsewhere_member = Membership.objects.create(user=player, club=other_club)
    mine_elsewhere = make_notice(other_club, elsewhere_member, None)
    theirs = make_notice(club, other, None)
    r = login(player).post(url(club), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert "hidden" in r.content.decode()
    assert open_count(owner) == 0
    mine_elsewhere.refresh_from_db()
    assert mine_elsewhere.dismissed_at is None
    theirs.refresh_from_db()
    assert theirs.dismissed_at is None


@pytest.mark.story("U1310")
def test_plain_post_redirects_to_safe_next(club, login, player, owner):
    make_notice(club, owner)
    r = login(player).post(url(club), {"next": "/somewhere/"})
    assert r.status_code == 302
    assert r["Location"] == "/somewhere/"
    assert open_count(owner) == 0


@pytest.mark.story("U1310")
def test_plain_post_unsafe_next_goes_to_dashboard(club, login, player, owner):
    make_notice(club, owner)
    r = login(player).post(url(club), {"next": "https://evil.example/"})
    assert r["Location"] == reverse("accounts:player_dashboard", args=[club.slug])


@pytest.mark.story("U1310")
def test_get_is_405(club, login, player):
    assert login(player).get(url(club)).status_code == 405


@pytest.mark.story("U1311")
def test_sheet_dismiss_all_keeps_other_notices(club, login, player, owner, character):
    elsewhere = Character.objects.create(club=club, owner=owner, name="Bryn")
    make_notice(club, owner, character)
    make_notice(club, owner, character)
    kept_other = make_notice(club, owner, elsewhere, text="Bryn note")
    kept_none = make_notice(club, owner, None, text="Club note")
    r = login(player).post(url(club), {"character": character.pk}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "Club note" in body
    assert "Bryn note" in body
    assert open_count(owner) == 2
    kept_other.refresh_from_db()
    kept_none.refresh_from_db()
    assert kept_other.dismissed_at is None
    assert kept_none.dismissed_at is None


@pytest.mark.story("U1312")
def test_dashboard_button_needs_two_notices(club, login, player, owner, character):
    make_notice(club, owner)
    dash = reverse("accounts:player_dashboard", args=[club.slug])
    assert "Dismiss all" not in login(player).get(dash).content.decode()
    make_notice(club, owner)
    assert "Dismiss all" in login(player).get(dash).content.decode()


@pytest.mark.story("U1312")
def test_sheet_button_counts_this_characters_notices(club, login, player, owner, character):
    elsewhere = Character.objects.create(club=club, owner=owner, name="Bryn")
    make_notice(club, owner, character)
    make_notice(club, owner, elsewhere)
    assert "Dismiss all" not in login(player).get(sheet_url(club, character)).content.decode()
    make_notice(club, owner, character)
    assert "Dismiss all" in login(player).get(sheet_url(club, character)).content.decode()


@pytest.mark.story("U1312")
def test_sheet_button_hidden_from_game_master(club, login, game_master, owner, character):
    make_notice(club, owner, character)
    make_notice(club, owner, character)
    body = login(game_master).get(sheet_url(club, character)).content.decode()
    assert "Dismiss all" not in body


@pytest.mark.story("U1313")
def test_other_members_character_is_404(club, login, other_player, owner, character):
    n1 = make_notice(club, owner, character)
    r = login(other_player).post(url(club), {"character": character.pk}, HTTP_HX_REQUEST="true")
    assert r.status_code == 404
    n1.refresh_from_db()
    assert n1.dismissed_at is None


@pytest.mark.story("U1313")
def test_anonymous_post_dismisses_nothing(club, owner):
    make_notice(club, owner)
    Client().post(url(club))
    assert open_count(owner) == 1
