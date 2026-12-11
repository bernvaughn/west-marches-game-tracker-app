"""Tests for downtime points award notices (P27)."""

from datetime import UTC

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from downtime.services import award
from play_sessions.models import PlaySession
from player_characters.models import Character
from player_items.models import PlayerNotice

pytestmark = [pytest.mark.django_db, pytest.mark.story("P27")]


@pytest.fixture
def _make_club_and_users():
    club = Club.objects.create(name="Points Club", slug="points-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player = Membership.objects.create(user=player_user, club=club)
    other_user = User.objects.create_user(email="other@test.com", password="pass12345678")
    other = Membership.objects.create(user=other_user, club=club)

    char1 = Character.objects.create(name="Char One", club=club, owner=player)
    char2 = Character.objects.create(name="Char Two", club=club, owner=player)
    char3 = Character.objects.create(name="Other Char", club=club, owner=other)
    char_gm = Character.objects.create(name="GM Char", club=club, owner=gm)

    return club, gm, player, other, char1, char2, char3, char_gm


def test_award_points_gain_creates_notice_per_character(client, _make_club_and_users):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users
    client.force_login(gm.user)
    url = reverse("downtime:points_award", args=[club.slug])
    data = {
        "characters": [str(char1.pk), str(char2.pk), str(char3.pk), str(char_gm.pk)],
        "direction": "give",
        "points": "3",
        "note": "The Sunless Cellar",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302

    # Should create 3 notices: char1, char2 (player), char3 (other)
    # No notice for char_gm (GM is the owner/actor)
    notices = PlayerNotice.objects.for_club(club).filter(kind=PlayerNotice.Kind.GENERIC)
    assert notices.count() == 3
    notice_chars = set(notices.values_list("character_id", flat=True))
    assert char1.pk in notice_chars
    assert char2.pk in notice_chars
    assert char3.pk in notice_chars
    assert char_gm.pk not in notice_chars

    # Check notice text
    for notice in notices:
        assert "3 downtime points" in notice.text
        assert "The Sunless Cellar" in notice.text


def test_award_points_take_no_notice(client, _make_club_and_users):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users
    # Give characters some points first so they can be taken
    award([char1, char2], 5, "Setup", by=gm.user, kind="award", club=club)

    client.force_login(gm.user)
    url = reverse("downtime:points_award", args=[club.slug])
    data = {
        "characters": [str(char1.pk), str(char2.pk)],
        "direction": "take",
        "points": "2",
        "note": "Correction",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302

    # No notices for take/remove
    notices = PlayerNotice.objects.for_club(club).filter(kind=PlayerNotice.Kind.GENERIC)
    assert notices.count() == 0


def test_award_points_gm_own_character_no_notice(client, _make_club_and_users):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users
    client.force_login(gm.user)
    url = reverse("downtime:points_award", args=[club.slug])
    data = {
        "characters": [str(char_gm.pk)],
        "direction": "give",
        "points": "2",
        "note": "Test",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302

    notices = PlayerNotice.objects.for_club(club).filter(kind=PlayerNotice.Kind.GENERIC)
    assert notices.count() == 0


def test_award_points_with_session_returns_to_session_page(client, _make_club_and_users):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users

    session = PlaySession.objects.create(
        club=club,
        title="The Sunless Cellar",
        starts_at=timezone.datetime(2024, 6, 15, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 15, 22, 0, tzinfo=UTC),
    )

    client.force_login(gm.user)
    url = reverse("downtime:points_award", args=[club.slug]) + f"?session={session.pk}"
    data = {
        "characters": [str(char1.pk)],
        "direction": "give",
        "points": "2",
        "note": "Test",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302
    # Should redirect to session detail page
    assert f"/c/{club.slug}/sessions/{session.pk}/" in response.url


def test_award_points_without_session_redirects_to_points_page(client, _make_club_and_users):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users
    client.force_login(gm.user)
    url = reverse("downtime:points_award", args=[club.slug])
    data = {
        "characters": [str(char1.pk), str(char2.pk)],
        "direction": "give",
        "points": "2",
        "note": "Test",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302
    # Should redirect to points award page (multiple characters)
    assert "/downtime/points/" in response.url


def test_award_points_without_session_single_preselected_redirects_to_sheet(
    client, _make_club_and_users
):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users
    client.force_login(gm.user)
    # Preselect single character via query param
    url = reverse("downtime:points_award", args=[club.slug]) + f"?character={char1.pk}"
    data = {
        "characters": [str(char1.pk)],
        "direction": "give",
        "points": "2",
        "note": "Test",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302
    # Should redirect to character detail (single preselected character)
    assert f"/c/{club.slug}/characters/{char1.pk}/" in response.url


def test_award_points_singular_point_text(client, _make_club_and_users):
    club, gm, player, other, char1, char2, char3, char_gm = _make_club_and_users
    client.force_login(gm.user)
    url = reverse("downtime:points_award", args=[club.slug])
    data = {
        "characters": [str(char1.pk)],
        "direction": "give",
        "points": "1",
        "note": "Test",
        "date": "2024-06-15",
    }
    response = client.post(url, data)
    assert response.status_code == 302

    notices = PlayerNotice.objects.for_club(club).filter(kind=PlayerNotice.Kind.GENERIC)
    assert notices.count() == 1
    assert "1 downtime point" in notices.first().text
    assert "points" not in notices.first().text.split("point")[0]  # singular "point" not "points"
