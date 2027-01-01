"""The dashboard welcome card for a member with no character."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlaySession, SessionSettings

pytestmark = pytest.mark.story("U2334")


def _get(client, club):
    return client.get(reverse("accounts:player_dashboard", args=[club.slug]))


@pytest.fixture
def future_session(club):
    return PlaySession.objects.create(
        club=club, title="The Sunken Keep", starts_at=timezone.now() + timedelta(days=3)
    )


def test_no_character_sees_welcome_card(login, player, club, site_admin):
    club.owner = site_admin
    club.save()
    html = _get(login(player), club).content.decode()
    card = html[html.index('id="welcome-card"') :]
    assert "Welcome to Club A" in card
    assert card.count("btn-primary") == 1
    assert reverse("characters:guided", args=[club.slug]) in card
    assert "Make your character" in card
    assert "wm-plan-badge" not in html
    assert "No Character Selected" not in html


def test_welcome_card_shows_session_and_saves_answer(login, player, club, future_session):
    client = login(player)
    html = _get(client, club).content.decode()
    assert "The Sunken Keep" in html
    for label in ("Yes", "Maybe", "No"):
        assert f"\n      {label}\n" in html
    target = f"coming-up-rsvp-{future_session.pk}"
    response = client.post(
        reverse("play_sessions:rsvp_set", args=[club.slug, future_session.pk]),
        {"answer": "yes", "next": "/"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET=target,
    )
    assert response.status_code == 200
    assert target in response.content.decode()
    assert "You: Yes" in response.content.decode()


def test_no_session_block_without_session(login, player, club):
    assert "welcome-next-session" not in _get(login(player), club).content.decode()


def test_no_session_block_when_sessions_off(login, player, club, future_session, club_features_off):
    club_features_off(club, "sessions")
    assert "welcome-next-session" not in _get(login(player), club).content.decode()


def test_player_with_character_gets_normal_dashboard(login, player, club, character):
    html = _get(login(player), club).content.decode()
    assert 'id="welcome-card"' not in html
    assert "Aria" in html


def test_admin_without_character_goes_to_club_home(login, club_admin, club):
    response = _get(login(club_admin), club)
    assert response.status_code == 302
    assert response.url == reverse("club_home", args=[club.slug])


def test_admin_with_character_sees_plan_line(login, club_admin, club, site_admin):
    club.owner = site_admin
    club.save()
    from player_characters.models import Character

    owner = Membership.objects.get(user=club_admin, club=club)
    Character.objects.create(club=club, owner=owner, name="Boss")
    html = _get(login(club_admin), club).content.decode()
    assert 'id="welcome-card"' not in html
    assert "wm-plan-badge" in html


@pytest.mark.story("U2458")
def test_card_shows_when_and_place(login, player, club):
    PlaySession.objects.create(
        club=club,
        title="The Sunken Keep",
        location="Dragon's Den Games",
        starts_at=timezone.now() + timedelta(days=9),
    )
    html = _get(login(player), club).content.decode()
    assert "<time" in html
    assert " at " in html
    assert "in 9 days" in html
    assert "Dragon&#x27;s Den Games" in html


@pytest.mark.story("U2458")
def test_card_has_no_place_line_when_empty(login, player, club, future_session):
    html = _get(login(player), club).content.decode()
    block = html[html.index('id="welcome-next-session"') :]
    assert block.count("text-muted") == 2  # when text and points line only


@pytest.mark.story("U2458")
def test_answer_confirms_in_place_only_with_flag(login, player, club, future_session):
    client = login(player)
    url = reverse("play_sessions:rsvp_set", args=[club.slug, future_session.pk])
    headers = {"HTTP_HX_REQUEST": "true", "HTTP_HX_TARGET": f"coming-up-rsvp-{future_session.pk}"}
    first = _get(client, club).content.decode()
    assert "Saved. You answered" not in first
    assert 'name="confirm"' in first
    with_flag = client.post(url, {"answer": "maybe", "confirm": "1", "next": "/"}, **headers)
    text = with_flag.content.decode()
    assert 'role="status"' in text
    assert "Saved. You answered Maybe. You can change your answer until the session starts." in text
    without = client.post(url, {"answer": "no", "next": "/"}, **headers)
    assert "Saved. You answered" not in without.content.decode()


@pytest.mark.story("U2458")
def test_points_line_shows_club_number(login, player, club, future_session):
    html = _get(login(player), club).content.decode()
    assert "Answer to earn 1 downtime point." in html
    assert "make it before the session starts" in html
    SessionSettings.objects.create(club=club, rsvp_points=2)
    html = _get(login(player), club).content.decode()
    assert "Answer to earn 2 downtime points." in html
    assert "gets them when you make it" in html


@pytest.mark.story("U2458")
def test_no_points_line_when_downtime_off(login, player, club, future_session, club_features_off):
    club_features_off(club, "downtime")
    assert "downtime point" not in _get(login(player), club).content.decode()


@pytest.mark.story("U2458")
def test_no_points_line_at_zero_points(login, player, club, future_session):
    SessionSettings.objects.create(club=club, rsvp_points=0)
    assert "downtime point" not in _get(login(player), club).content.decode()


@pytest.mark.story("U2458")
def test_no_points_line_without_session(login, player, club):
    assert "downtime point" not in _get(login(player), club).content.decode()
