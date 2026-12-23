"""A94: agents read the club's play sessions (read only, club scoped, no GM notes)."""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlaySession, SessionAttendance, SessionAward
from player_characters.models import Character

pytestmark = [pytest.mark.story("A94"), pytest.mark.django_db]

SECRET = "SECRET-GM-TEXT"


@pytest.fixture
def world(club, other_club, player, gm_connection, other_club_gm_connection):
    now = timezone.now()
    owner = Membership.objects.get(user=player, club=club)
    zed = Character.objects.create(club=club, owner=owner, name="Zed")
    amy = Character.objects.create(club=club, owner=owner, name="Amy")
    past = PlaySession.objects.create(
        club=club,
        title="Old Crypt",
        starts_at=now - timedelta(days=7),
        notes="Public notes",
        recap="Recap text",
        gm_notes=SECRET,
    )
    soon = PlaySession.objects.create(
        club=club, title="Next Crypt", starts_at=now + timedelta(days=2)
    )
    later = PlaySession.objects.create(
        club=club, title="Far Keep", starts_at=now + timedelta(days=9)
    )
    foreign = PlaySession.objects.create(
        club=other_club, title="Foreign", starts_at=now, gm_notes=SECRET
    )
    SessionAttendance.objects.create(session=past, character=zed, played=True)
    SessionAttendance.objects.create(session=past, character=amy, played=False)
    SessionAward.objects.create(session=past, character=zed, points=2)
    return {
        "secret": gm_connection[1],
        "other": other_club_gm_connection[1],
        "past": past,
        "soon": soon,
        "later": later,
        "foreign": foreign,
        "zed": zed,
    }


def _data(call, secret, tool, **kw):
    err, res = call(secret, tool, **kw)
    assert not err, res
    return res["structuredContent"]


def test_list_sessions_is_club_scoped(call, world):
    data = _data(call, world["secret"], "list_sessions")
    titles = [s["title"] for s in data["sessions"]]
    assert titles == ["Far Keep", "Next Crypt", "Old Crypt"]
    assert "Foreign" not in titles
    by_title = {s["title"]: s for s in data["sessions"]}
    assert by_title["Old Crypt"]["played_count"] == 1


def test_list_sessions_status_search_and_paging(call, world):
    secret = world["secret"]
    up = _data(call, secret, "list_sessions", status=" Upcoming ")
    assert [s["title"] for s in up["sessions"]] == ["Next Crypt", "Far Keep"]
    past = _data(call, secret, "list_sessions", status="past")
    assert [s["title"] for s in past["sessions"]] == ["Old Crypt"]
    found = _data(call, secret, "list_sessions", search="crypt")
    assert found["total"] == 2
    page = _data(call, secret, "list_sessions", limit=1)
    assert page["total"] == 3
    assert page["has_more"] is True
    err, res = call(secret, "list_sessions", status="soon")
    assert err
    assert "Unknown status 'soon'" in json.dumps(res)


def test_get_session_returns_attendance_and_awards(call, world):
    data = _data(call, world["secret"], "get_session", session_id=world["past"].pk)
    assert data["notes"] == "Public notes"
    assert data["recap"] == "Recap text"
    assert [(a["character_name"], a["played"]) for a in data["attendance"]] == [
        ("Amy", False),
        ("Zed", True),
    ]
    assert data["attendance"][1]["character_id"] == world["zed"].pk
    assert data["awards"] == [
        {"character_id": world["zed"].pk, "character_name": "Zed", "points": 2}
    ]


def test_get_session_unknown_or_other_club_is_an_error(call, world):
    for session_id in (999999, world["foreign"].pk):
        err, res = call(world["secret"], "get_session", session_id=session_id)
        assert err
        assert f"No session with id {session_id}" in json.dumps(res)


def test_gm_notes_never_appear(call, world):
    for tool, kw in (
        ("list_sessions", {}),
        ("get_session", {"session_id": world["past"].pk}),
    ):
        err, res = call(world["secret"], tool, **kw)
        assert not err
        raw = json.dumps(res)
        assert SECRET not in raw
        assert "gm_notes" not in raw
        assert "confirmed_by" not in raw


def test_sessions_off_refuses_tools_and_topic(
    call, describe_via_mcp, club, club_features_off, world
):
    club_features_off(club, "sessions")
    secret = world["secret"]
    assert call(secret, "list_sessions")[0]
    assert call(secret, "get_session", session_id=world["past"].pk)[0]
    assert describe_via_mcp(secret, topic="sessions")[0]
    _, data = describe_via_mcp(secret)
    features = {f["key"]: f for f in data["features"]}
    assert features["sessions"]["enabled"] is False


def test_sessions_topic_lists_both_tools(describe_via_mcp, world):
    err, data = describe_via_mcp(world["secret"], topic="sessions")
    assert not err
    assert "list_sessions" in json.dumps(data)
    assert "get_session" in json.dumps(data)


def test_tools_return_cancel_reason(call, world):
    PlaySession.objects.filter(pk=world["past"].pk).update(cancelled=True, cancel_reason="Rain")
    data = _data(call, world["secret"], "list_sessions")
    by_title = {s["title"]: s for s in data["sessions"]}
    assert by_title["Old Crypt"]["cancel_reason"] == "Rain"
    assert by_title["Far Keep"]["cancel_reason"] == ""
    one = _data(call, world["secret"], "get_session", session_id=world["past"].pk)
    assert one["cancel_reason"] == "Rain"
