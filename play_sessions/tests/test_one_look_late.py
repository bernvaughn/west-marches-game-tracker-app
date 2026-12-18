from datetime import UTC, datetime

import pytest
from django.urls import reverse

from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


@pytest.mark.story("U639")
def test_wrapup_back_link_names_session(login, game_master, url):
    body = login(game_master).get(url).content.decode()
    assert "Back to Raid" in body


@pytest.mark.story("U660")
def test_wrapup_without_attendance_shows_empty_panel(login, game_master, url):
    body = login(game_master).get(url).content.decode()
    assert "wm-empty" in body
    assert "No one is marked as played yet." in body
    assert "Take attendance" in body


@pytest.mark.story("U639")
def test_rumour_board_back_link(login, club, game_master, player):
    board = reverse("play_sessions:rumour_board", args=[club.slug])
    for user in (player, game_master):
        assert "Back to Sessions" in login(user).get(board).content.decode()
