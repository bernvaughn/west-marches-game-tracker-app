"""Session attendance and the Last session card recognize table GMs."""

from datetime import timedelta

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import last_session
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionTable
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2364")]


@pytest.fixture
def game():
    club = Club.objects.create(name="C", slug="c", timezone="UTC")
    session = PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() - timedelta(days=1)
    )
    gm = User.objects.create_user(email="gm@x.com", display_name="Gwen")
    member = Membership.objects.create(user=gm, club=club, is_game_master=True)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    player = User.objects.create_user(email="p@x.com", display_name="Pia")
    owner = Membership.objects.create(user=player, club=club)
    char = Character.objects.create(name="Aria", club=club, owner=owner)
    return session, member, char


def _page(client, session, user):
    client.force_login(user)
    url = reverse(
        "play_sessions:session_detail", kwargs={"club_slug": session.club.slug, "pk": session.pk}
    )
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def _card(session, member, character=None):
    context = last_session.build(session.club, member, character, timezone.now())
    return render_to_string(
        "play_sessions/_dashboard_last_session.html",
        {"provider_context": {"last_session": context, "club": session.club}, "club": session.club},
    )


@pytest.mark.parametrize("guest", [False, True])
def test_gm_attended_without_playing(game, client, guest):
    session, member, char = game
    if guest:
        member.is_game_master = False
        member.save()
        Character.objects.create(name="Cora", club=session.club, owner=member)
    table = SessionTable.objects.create(
        session=session, gm=member.user, gm_is_guest=guest, name="Dragon Hall"
    )
    SessionAttendance.objects.create(session=session, character=char, played=True, table=table)
    for viewer in (char.owner.user, member.user):
        body = _page(client, session, viewer)
        assert "Said yes, did not come" not in body
        assert "Ran a table: Gwen (Dragon Hall)" in body
    card = _card(session, member)
    assert "You ran <strong>Dragon Hall</strong>." in card
    assert "You did not play" not in card
    assert "You said yes but did not come" not in card


def test_gm_also_played_and_another_yes_was_absent(game, client):
    session, member, char = game
    SessionTable.objects.create(session=session, gm=member.user, name="Dragon Hall")
    other = SessionTable.objects.create(session=session, name="Tower")
    played = Character.objects.create(name="Cora", club=session.club, owner=member)
    SessionAttendance.objects.create(session=session, character=played, played=True, table=other)
    PlayerRSVP.objects.create(session=session, member=char.owner, answer="yes")
    body = _page(client, session, member.user)
    assert "Ran a table: Gwen (Dragon Hall)" in body
    assert "Played: Cora" in body
    assert "Said yes, did not come: Pia</p>" in body
    card = _card(session, member, played)
    assert "You played as <strong>Cora</strong>" in card
    assert "You ran <strong>Dragon Hall</strong>" in card
    assert "You said yes but did not come" in _card(session, char.owner, char)


def test_pending_attendance_does_not_confirm_gm(game, client):
    session, member, char = game
    SessionTable.objects.create(session=session, gm=member.user, name="Dragon Hall")
    assert "Ran a table:" not in _page(client, session, char.owner.user)
    assert "You ran" not in _card(session, member)
