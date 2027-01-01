"""Last session card: own table first, no-shows. Session page: who said yes and did not come."""

from datetime import UTC

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import last_session
from play_sessions.hooks_attendance import no_shows
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionTable
from play_sessions.tables import default_table
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1462")]

NOW = timezone.datetime(2024, 6, 1, tzinfo=UTC)


@pytest.fixture
def setup():
    club = Club.objects.create(name="C", slug="c", timezone="UTC")
    user = User.objects.create_user(email="p@x.com", password="pw", display_name="Pia")
    member = Membership.objects.create(user=user, club=club)
    char = Character.objects.create(name="Aria", club=club, owner=member)
    gm = User.objects.create_user(email="g@x.com", password="pw", display_name="Gus")
    session = PlaySession.objects.create(
        club=club,
        title="S",
        starts_at=timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        recap="Club recap.",
    )
    return club, member, char, gm, session


def _card(club, member, char):
    ctx = last_session.build(club, member, char, NOW)
    return ctx, render_to_string(
        "play_sessions/_dashboard_last_session.html",
        {"provider_context": {"last_session": ctx, "club": club}, "club": club},
    )


def _other_member(club, name="Bo"):
    user = User.objects.create_user(email=f"{name}@x.com", password="pw", display_name=name)
    member = Membership.objects.create(user=user, club=club)
    return member, Character.objects.create(name=f"{name}Char", club=club, owner=member)


def test_own_table_first_headed_by_label(setup):
    club, member, char, gm, session = setup
    table = SessionTable.objects.create(session=session, gm=gm, name="Dragon Hall", recap="Two.")
    SessionAttendance.objects.create(session=session, character=char, played=True, table=table)
    ctx, html = _card(club, member, char)
    recaps = ctx["session"]["recaps"]
    assert [r["text"] for r in recaps] == ["Two.", "Club recap."]
    assert recaps[0]["is_own"] and not recaps[1]["is_own"]
    assert html.index("Dragon Hall") < html.index("Club table")
    assert "(your table)" in html


def test_seat_without_table_marks_club_table(setup):
    club, member, char, gm, session = setup
    SessionTable.objects.create(session=session, gm=gm, name="Dragon Hall", recap="Two.")
    SessionAttendance.objects.create(session=session, character=char, played=True)
    ctx, _html = _card(club, member, char)
    own = [r for r in ctx["session"]["recaps"] if r["is_own"]]
    assert [r["table_id"] for r in own] == [default_table(session).pk]


def test_yes_without_seat_did_not_come(setup):
    club, member, char, gm, session = setup
    other, other_char = _other_member(club)
    SessionAttendance.objects.create(session=session, character=other_char, played=True)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    ctx, html = _card(club, member, char)
    assert ctx["no_show"] is True
    assert "You said yes but did not come." in html
    assert not any(r["is_own"] for r in ctx["session"]["recaps"])
    assert "(your table)" not in html


@pytest.mark.parametrize("answer", ["maybe", "no"])
def test_maybe_or_no_without_seat_did_not_play(setup, answer):
    club, member, char, _gm, session = setup
    other, other_char = _other_member(club)
    SessionAttendance.objects.create(session=session, character=other_char, played=True)
    PlayerRSVP.objects.create(session=session, member=member, answer=answer)
    _ctx, html = _card(club, member, char)
    assert "You did not play." in html
    assert "did not come" not in html


def test_pending_attendance_is_not_a_no_show(setup):
    club, member, char, _gm, session = setup
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    ctx, html = _card(club, member, char)
    assert ctx["no_show"] is False
    assert "Attendance has not been taken yet." in html


def test_no_shows_helper(setup):
    club, member, char, _gm, session = setup
    seated, seated_char = _other_member(club, "Cy")
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    PlayerRSVP.objects.create(session=session, member=seated, answer="yes")
    assert no_shows(session) == []  # attendance not taken
    SessionAttendance.objects.create(session=session, character=seated_char, played=True)
    assert no_shows(session) == [member]


def _page(client, club, session, user):
    url = reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    client.force_login(user)
    return client.get(url)


@pytest.fixture
def attended(setup):
    club, member, char, gm, session = setup
    seated, seated_char = _other_member(club, "Cy")
    SessionAttendance.objects.create(session=session, character=seated_char, played=True)
    PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    PlayerRSVP.objects.create(session=session, member=seated, answer="yes")
    return club, member, seated, gm, session


def _assert_hidden(response):
    body = response.content.decode()
    assert "did not come" not in body
    assert "Played:" in body
    assert not any("no_shows" in ctx for ctx in response.context)


@pytest.mark.story("U2455")
def test_player_does_not_see_no_show(attended, client):
    club, _member, seated, _gm, session = attended
    _assert_hidden(_page(client, club, session, seated.user))


@pytest.mark.story("U2455")
def test_no_show_themself_does_not_see_line(attended, client):
    club, member, _seated, _gm, session = attended
    _assert_hidden(_page(client, club, session, member.user))


@pytest.mark.story("U2455")
def test_guest_gm_does_not_see_no_show(attended, client):
    club, _member, _seated, gm, session = attended
    Membership.objects.create(user=gm, club=club)
    SessionTable.objects.create(session=session, gm=gm, name="Guest", gm_is_guest=True)
    response = _page(client, club, session, gm)
    _assert_hidden(response)
    assert "Ran a table:" in response.content.decode()


@pytest.mark.story("U2455")
def test_gm_sees_no_show(attended, client):
    club, _member, _seated, gm, session = attended
    Membership.objects.create(user=gm, club=club, is_game_master=True)
    body = _page(client, club, session, gm).content.decode()
    assert "Said yes, did not come: Pia" in body


@pytest.mark.story("U2455")
def test_club_admin_sees_no_show(attended, client):
    club, _member, _seated, gm, session = attended
    Membership.objects.create(user=gm, club=club, is_club_admin=True)
    body = _page(client, club, session, gm).content.decode()
    assert "Said yes, did not come: Pia" in body
