"""A session guest GM uses the whole-session roster, and nothing else."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlayerRSVP, PlaySession, SessionGuestGM, SessionWrapup
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2438")]

PRIVATE = {
    "personality_traits": "Hums sea shanties",
    "ideals": "Justice for sailors",
    "bonds": "My lost crew",
    "flaws": "Fears the tide",
}


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(hours=1)
    )


@pytest.fixture
def hero(character, session):
    character.physical_description = "Red hair"
    for field, value in PRIVATE.items():
        setattr(character, field, value)
    character.save()
    PlayerRSVP.objects.create(session=session, member=character.owner, answer=PlayerRSVP.Answer.YES)
    return character


@pytest.fixture
def guest(club, session, other_player):
    member = Membership.objects.get(club=club, user=other_player)
    return SessionGuestGM.objects.create(session=session, membership=member)


def _roster(club, session):
    return reverse("play_tracker:roster", args=[club.slug, session.pk])


def test_open_and_save(club, session, hero, guest, other_player, login):
    client = login(other_player)
    response = client.get(_roster(club, session))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Aria" in html
    assert "Red hair" in html
    assert not any(value in html for value in PRIVATE.values())
    save = reverse("play_tracker:roster_save", args=[club.slug, session.pk])
    saved = client.post(save, {"key": f"c{hero.pk}", "field": "notes", "value": "hi"})
    assert saved.status_code == 302


def test_not_named_is_refused(club, session, hero, other_player, login):
    assert login(other_player).get(_roster(club, session)).status_code == 403


def test_other_session(club, session, hero, guest, other_player, login):
    other = PlaySession.objects.create(club=club, title="Next", starts_at=timezone.now())
    assert login(other_player).get(_roster(club, other)).status_code == 403


def test_other_table_is_404(club, session, guest, other_player, login):
    assert login(other_player).get(_roster(club, session) + "?table=999").status_code == 404


def test_access_ends_after_wrapup(club, session, guest, other_player, game_master, login):
    SessionWrapup.objects.create(session=session, created_by=game_master)
    assert login(other_player).get(_roster(club, session)).status_code == 403


def test_access_ends_after_cancel(club, session, guest, other_player, login):
    session.cancelled = True
    session.save()
    assert login(other_player).get(_roster(club, session)).status_code == 403


def test_access_ends_after_removal(club, session, guest, other_player, login):
    guest.delete()
    assert login(other_player).get(_roster(club, session)).status_code == 403


def test_no_other_access(club, session, guest, other_player, login):
    client = login(other_player)
    urls = [
        reverse("play_tracker:roster_paper", args=[club.slug]),
        reverse("play_sessions:attendance", args=[club.slug, session.pk]),
        reverse("play_sessions:wrapup_tables", args=[club.slug, session.pk]),
    ]
    for url in urls:
        assert client.get(url).status_code in (302, 403, 404), url
        assert client.get(url).status_code != 200, url
    add = reverse("play_sessions:table_add", args=[club.slug, session.pk])
    assert client.post(add, {}).status_code == 403
    guest_add = reverse("play_sessions:session_guest_add", args=[club.slug, session.pk])
    assert client.post(guest_add, {}).status_code == 403


def test_dashboard_line(club, session, guest, other_player, player, login):
    for who in (other_player, player):
        Character.objects.get_or_create(
            club=club, owner=Membership.objects.get(club=club, user=who), defaults={"name": "Zed"}
        )
    url = reverse("accounts:player_dashboard", args=[club.slug])
    html = login(other_player).get(url).content.decode()
    assert "You are a guest GM for this session" in html
    assert _roster(club, session) in html
    assert "guest GM for this session" not in login(player).get(url).content.decode()
    guest.delete()
    assert "guest GM for this session" not in login(other_player).get(url).content.decode()
