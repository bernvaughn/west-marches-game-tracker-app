"""Tests for the 'Last session' dashboard card attendance pending behavior (P28).

These tests verify that sessions with no attendance rows are treated as
"attendance not taken" and do not count as missed sessions for streak/tally.
"""

from datetime import UTC, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import last_session
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("P28")]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def club_and_data():
    club = Club.objects.create(name="Test Club", slug="test-club", timezone="America/New_York")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player2_user = User.objects.create_user(email="player2@test.com", password="pass12345678")

    gm_membership = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    player_membership = Membership.objects.create(user=player_user, club=club)
    player2_membership = Membership.objects.create(user=player2_user, club=club)

    char1 = Character.objects.create(name="Aria Windrunner", club=club, owner=player_membership)
    char2 = Character.objects.create(name="Borin Stonefist", club=club, owner=player_membership)
    char3 = Character.objects.create(name="Other Hero", club=club, owner=player2_membership)

    return {
        "club": club,
        "gm_user": gm_user,
        "gm_membership": gm_membership,
        "player_user": player_user,
        "player_membership": player_membership,
        "player2_user": player2_user,
        "player2_membership": player2_membership,
        "char1": char1,
        "char2": char2,
        "char3": char3,
    }


def _make_session(club, starts_at, ends_at=None, cancelled=False, recap="", gm_notes=""):
    return PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=starts_at,
        ends_at=ends_at,
        recap=recap,
        gm_notes=gm_notes,
        cancelled=cancelled,
    )


# ---------------------------------------------------------------------------
# Attendance pending tests (build)
# ---------------------------------------------------------------------------


def test_attendance_pending_true_when_no_attendance_rows(club_and_data):
    """No attendance rows at all -> attendance_pending True, played_as None."""
    club = club_and_data["club"]
    club_and_data["gm_membership"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    _make_session(
        club,
        timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        timezone.datetime(2024, 5, 15, 22, 0, tzinfo=UTC),
        recap="Session recap",
    )
    # No attendance rows at all
    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    result = last_session.build(club, membership, char, now)

    assert result["attendance_pending"] is True
    assert result["played_as"] is None


def test_attendance_pending_false_when_attendance_rows_exist(club_and_data):
    """Any attendance row for the session -> attendance_pending False."""
    club = club_and_data["club"]
    club_and_data["gm_membership"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]
    char3 = club_and_data["char3"]  # Another player's character

    session = _make_session(
        club,
        timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        timezone.datetime(2024, 5, 15, 22, 0, tzinfo=UTC),
        recap="Session recap",
    )
    # Attendance taken for another character only
    SessionAttendance.objects.create(session=session, character=char3, played=True)

    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    result = last_session.build(club, membership, char, now)

    assert result["attendance_pending"] is False
    assert result["played_as"] is None  # This player didn't play


def test_attendance_pending_false_when_player_ticked(club_and_data):
    """Player's own attendance row -> attendance_pending False, played_as set."""
    club = club_and_data["club"]
    club_and_data["gm_membership"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    session = _make_session(
        club,
        timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        timezone.datetime(2024, 5, 15, 22, 0, tzinfo=UTC),
        recap="Session recap",
    )
    SessionAttendance.objects.create(session=session, character=char, played=True)

    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    result = last_session.build(club, membership, char, now)

    assert result["attendance_pending"] is False
    assert result["played_as"] == "Aria Windrunner"


def test_attendance_pending_false_when_player_marked_not_played(club_and_data):
    """Attendance row with played=False -> attendance_pending False, played_as None."""
    club = club_and_data["club"]
    club_and_data["gm_membership"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    session = _make_session(
        club,
        timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        timezone.datetime(2024, 5, 15, 22, 0, tzinfo=UTC),
        recap="Session recap",
    )
    SessionAttendance.objects.create(session=session, character=char, played=False)

    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    result = last_session.build(club, membership, char, now)

    assert result["attendance_pending"] is False
    assert result["played_as"] is None


# ---------------------------------------------------------------------------
# Dashboard integration tests for attendance pending
# ---------------------------------------------------------------------------


def test_dashboard_shows_attendance_pending_when_no_rows(club_and_data, client):
    """Dashboard renders 'Attendance has not been taken yet.' when no rows."""
    club = club_and_data["club"]
    player_user = club_and_data["player_user"]
    club_and_data["player_membership"]
    club_and_data["gm_membership"]
    club_and_data["char1"]

    _make_session(
        club,
        timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        timezone.datetime(2024, 5, 15, 22, 0, tzinfo=UTC),
        recap="Session recap",
    )
    # No attendance rows

    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(timezone, "now", lambda: now)
        client.force_login(player_user)
        url = reverse("accounts:player_dashboard", args=[club.slug])
        response = client.get(url)

    assert response.status_code == 200
    assert b"Attendance has not been taken yet." in response.content
    assert b"You did not play." not in response.content


def test_dashboard_shows_did_not_play_when_other_character_attended(club_and_data, client):
    """Dashboard shows 'You did not play.' when attendance taken but player absent."""
    club = club_and_data["club"]
    player_user = club_and_data["player_user"]
    club_and_data["player_membership"]
    club_and_data["gm_membership"]
    club_and_data["char1"]
    char3 = club_and_data["char3"]

    session = _make_session(
        club,
        timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        timezone.datetime(2024, 5, 15, 22, 0, tzinfo=UTC),
        recap="Session recap",
    )
    # Another player attended
    SessionAttendance.objects.create(session=session, character=char3, played=True)

    now = timezone.datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    with pytest.MonkeyPatch().context() as mp:
        mp.setattr(timezone, "now", lambda: now)
        client.force_login(player_user)
        url = reverse("accounts:player_dashboard", args=[club.slug])
        response = client.get(url)

    assert response.status_code == 200
    assert b"You did not play." in response.content
    assert b"Attendance has not been taken yet." not in response.content


# ---------------------------------------------------------------------------
# Streak tests with attendance pending
# ---------------------------------------------------------------------------


_STREAK_NOW = timezone.datetime(2024, 6, 10, 12, 0, tzinfo=UTC)


def _make_ended_session(club, day_offset, cancelled=False):
    starts = timezone.datetime(2024, 6, 1 + day_offset, 18, 0, tzinfo=UTC)
    return _make_session(club, starts, starts + timedelta(hours=4), cancelled=cancelled)


def _attend(char, session, played=True):
    SessionAttendance.objects.create(session=session, character=char, played=played)


def test_streak_skips_unattended_session(club_and_data):
    """Unattended session (no rows) does not break streak.

    Play, unattended, play -> streak 2 (unattended skipped).
    """
    club = club_and_data["club"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)

    # Unattended session: no attendance rows at all
    _make_ended_session(club, 1)

    s3 = _make_ended_session(club, 2)
    _attend(char, s3, played=True)

    current, best = last_session.streak_stats(char, _STREAK_NOW)
    assert (current, best) == (2, 2)

    result = last_session.build(club, membership, char, _STREAK_NOW)
    assert result["streak"] == 2
    assert result["streak_is_best"] is True


def test_streak_skips_multiple_unattended_sessions(club_and_data):
    """Multiple unattended sessions in a row are all skipped.

    Play, unattended, unattended, play -> streak 2.
    """
    club = club_and_data["club"]
    char = club_and_data["char1"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)

    _make_ended_session(club, 1)  # unattended
    _make_ended_session(club, 2)  # unattended

    s4 = _make_ended_session(club, 3)
    _attend(char, s4, played=True)

    current, best = last_session.streak_stats(char, _STREAK_NOW)
    assert (current, best) == (2, 2)


def test_unattended_session_between_played_does_not_break_streak(club_and_data):
    """An unattended session between two played sessions does not break the streak.

    This is the key P28 scenario: player played, GM hasn't taken attendance yet,
    player played again -> streak should be 2.
    """
    club = club_and_data["club"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)

    # Unattended session (attendance not taken yet)
    _make_ended_session(club, 1)

    s3 = _make_ended_session(club, 2)
    _attend(char, s3, played=True)

    current, best = last_session.streak_stats(char, _STREAK_NOW)
    assert (current, best) == (2, 2)

    result = last_session.build(club, membership, char, _STREAK_NOW)
    assert result["streak"] == 2
    assert result["streak_is_best"] is True


def test_streak_zero_when_attendance_taken_and_player_missed(club_and_data):
    """Attendance taken but player has no row -> counts as missed, breaks streak.

    Play, attendance taken for others only (player missed), play -> streak 1.
    """
    club = club_and_data["club"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]
    char3 = club_and_data["char3"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)

    # Attendance taken: another player attended, but this player has no row
    s2 = _make_ended_session(club, 1)
    _attend(char3, s2, played=True)

    s3 = _make_ended_session(club, 2)
    _attend(char, s3, played=True)

    current, best = last_session.streak_stats(char, _STREAK_NOW)
    # The middle session counts as missed because attendance was taken
    assert (current, best) == (1, 1)

    result = last_session.build(club, membership, char, _STREAK_NOW)
    assert result["streak"] == 0  # Below STREAK_MIN
    assert result["streak_is_best"] is False


def test_streak_played_false_still_breaks_streak(club_and_data):
    """Attendance taken with played=False still breaks the streak."""
    club = club_and_data["club"]
    char = club_and_data["char1"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)

    s2 = _make_ended_session(club, 1)
    _attend(char, s2, played=False)  # Explicitly marked as not played

    s3 = _make_ended_session(club, 2)
    _attend(char, s3, played=True)

    current, best = last_session.streak_stats(char, _STREAK_NOW)
    assert (current, best) == (1, 1)


def test_tally_ignores_unattended_sessions(club_and_data):
    """Tally only counts played=True on ended sessions; unattended sessions don't count.

    This test verifies tally behavior is unchanged (it already only counts played=True).
    """
    club = club_and_data["club"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)

    _make_ended_session(club, 1)  # unattended

    s3 = _make_ended_session(club, 2)
    _attend(char, s3, played=True)

    now = _STREAK_NOW
    result = last_session.build(club, membership, char, now)

    assert result["tally"] == 2  # Only the two played=True sessions


def test_milestones_ignore_unattended_sessions(club_and_data):
    """Milestones only count played=True sessions; unattended don't contribute."""
    club = club_and_data["club"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    # Create 5 sessions but only 4 with played=True (one unattended in middle)
    for i in range(5):
        s = _make_ended_session(club, i)
        if i != 2:  # Skip session 2 (unattended)
            _attend(char, s, played=True)

    now = _STREAK_NOW
    result = last_session.build(club, membership, char, now)

    # Only 4 played sessions
    assert result["tally"] == 4
    assert result["milestones"][0]["earned"] is True  # 1
    assert result["milestones"][1]["earned"] is False  # 5 not reached


def test_streak_unattended_session_at_end_skipped(club_and_data):
    """Latest session unattended -> streak continues from previous played.

    Play, play, unattended -> streak 2 (not 0).
    """
    club = club_and_data["club"]
    membership = club_and_data["player_membership"]
    char = club_and_data["char1"]

    s1 = _make_ended_session(club, 0)
    _attend(char, s1, played=True)
    s2 = _make_ended_session(club, 1)
    _attend(char, s2, played=True)
    _make_ended_session(club, 2)  # Latest session unattended

    current, best = last_session.streak_stats(char, _STREAK_NOW)
    assert (current, best) == (2, 2)

    result = last_session.build(club, membership, char, _STREAK_NOW)
    assert result["streak"] == 2
    assert result["streak_is_best"] is True
