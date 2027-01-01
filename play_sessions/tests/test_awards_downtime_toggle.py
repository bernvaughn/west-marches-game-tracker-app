"""Held attendance points while downtime is off, paid on switch-on (U234, U235)."""

from datetime import datetime

import pytest
from django.utils import timezone

from accounts.features import set_feature
from accounts.models import Club, Membership, User
from downtime.held_points import turn_downtime_on
from downtime.models import DowntimePointEntry
from play_sessions import core
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionAward,
    SessionSettings,
)
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U234"), pytest.mark.story("U235")]


def _make_club_and_users():
    club = Club.objects.create(name="Test Club", slug="test", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    other_club = Club.objects.create(name="Other Club", slug="other", timezone="UTC")
    other_gm = User.objects.create_user(email="othergm@test.com", password="pass12345678")
    Membership.objects.create(user=other_gm, club=other_club, is_game_master=True)
    return club, gm_user, other_club, other_gm


def _make_session(club, gm_user):
    Membership.objects.get(user=gm_user, club=club)
    return PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.make_aware(datetime(2024, 6, 15, 18, 0)),
    )


def _make_characters(club, gm_user):
    membership = Membership.objects.get(user=gm_user, club=club)
    char1 = Character.objects.create(name="Hero One", club=club, owner=membership)
    char2 = Character.objects.create(name="Hero Two", club=club, owner=membership)
    return char1, char2


def _attendance(session, character, played, by):
    SessionAttendance.objects.create(
        session=session, character=character, played=played, confirmed_by=by
    )


def _send_attendance_saved(session, characters, by):
    return core.attendance_saved.send(sender=None, session=session, characters=characters, by=by)


def _notices(responses):
    return responses[0][1] if responses else []


class TestHoldWhileOff:
    """With downtime off, attendance is recorded but points are held, not paid."""

    def test_attendance_held_while_downtime_off(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        set_feature(club, "downtime", False)
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)

        _attendance(session, char1, played=True, by=gm_user)
        responses = _send_attendance_saved(session, [char1], gm_user)

        # Attendance row saved
        assert SessionAttendance.objects.filter(session=session, character=char1).count() == 1
        # No downtime point entry
        assert DowntimePointEntry.objects.filter(character=char1).count() == 0
        # Hold recorded on the award row
        award = SessionAward.objects.get(session=session, character=char1)
        assert award.points == 0
        assert award.held_points == 3
        # GM notice
        assert (
            "Downtime is off. 3 points are held. A club admin chooses whether to pay them "
            "when downtime is turned on."
        ) in _notices(responses)

    def test_attendance_held_notice_for_one_point(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=1)
        set_feature(club, "downtime", False)
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)

        _attendance(session, char1, played=True, by=gm_user)
        responses = _send_attendance_saved(session, [char1], gm_user)

        assert (
            "Downtime is off. 1 point is held. A club admin chooses whether to pay it "
            "when downtime is turned on."
        ) in _notices(responses)

    def test_no_hold_when_award_points_zero(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=0)
        set_feature(club, "downtime", False)
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)

        _attendance(session, char1, played=True, by=gm_user)
        _send_attendance_saved(session, [char1], gm_user)

        assert SessionAward.objects.filter(session=session, character=char1).count() == 0
        assert DowntimePointEntry.objects.filter(character=char1).count() == 0

    def test_unplayed_character_holds_zero(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        set_feature(club, "downtime", False)
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)

        _attendance(session, char1, played=False, by=gm_user)
        _send_attendance_saved(session, [char1], gm_user)

        award = SessionAward.objects.get(session=session, character=char1)
        assert award.points == 0
        assert award.held_points == 0


class TestCatchUpOnSwitchOn:
    """Switching downtime on pays the held points once."""

    def test_catch_up_pays_held_once(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        set_feature(club, "downtime", False)
        session = _make_session(club, gm_user)
        char1, char2 = _make_characters(club, gm_user)

        _attendance(session, char1, played=True, by=gm_user)
        _attendance(session, char2, played=True, by=gm_user)
        _send_attendance_saved(session, [char1, char2], gm_user)

        assert DowntimePointEntry.objects.count() == 0

        # Switch downtime on: one entry per played character
        turn_downtime_on(club)

        entries = DowntimePointEntry.objects.order_by("created")
        assert entries.count() == 2
        assert entries.filter(character=char1, delta=3).exists()
        assert entries.filter(character=char2, delta=3).exists()
        assert all("Attended Test Session on 15 Jun 2024" in e.note for e in entries)

        # Holds cleared
        assert (
            SessionAward.objects.filter(session=session).exclude(held_points__isnull=True).count()
            == 0
        )

        # Balances paid
        from downtime.services import balance

        assert balance(char1) == 3
        assert balance(char2) == 3

    def test_second_toggle_pays_nothing_more(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        set_feature(club, "downtime", False)
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)

        _attendance(session, char1, played=True, by=gm_user)
        _send_attendance_saved(session, [char1], gm_user)

        turn_downtime_on(club)
        assert DowntimePointEntry.objects.filter(character=char1).count() == 1

        # Toggle off and on again: nothing held, nothing paid
        set_feature(club, "downtime", False)
        turn_downtime_on(club)
        assert DowntimePointEntry.objects.filter(character=char1).count() == 1

    def test_another_clubs_held_awards_untouched(self):
        club, gm_user, other_club, other_gm = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        SessionSettings.objects.create(club=other_club, award_points=3)
        set_feature(club, "downtime", False)
        set_feature(other_club, "downtime", False)
        session = _make_session(club, gm_user)
        other_session = _make_session(other_club, other_gm)
        char1, _ = _make_characters(club, gm_user)
        other_char, _ = _make_characters(other_club, other_gm)

        _attendance(session, char1, played=True, by=gm_user)
        _attendance(other_session, other_char, played=True, by=other_gm)
        _send_attendance_saved(session, [char1], gm_user)
        _send_attendance_saved(other_session, [other_char], other_gm)

        # Switch only this club on
        turn_downtime_on(club)

        assert DowntimePointEntry.objects.filter(character=char1).count() == 1
        assert DowntimePointEntry.objects.filter(character=other_char).count() == 0
        assert (
            SessionAward.objects.get(session=other_session, character=other_char).held_points == 3
        )


class TestEditWhileOff:
    """Edits while downtime off are held and resolved on switch-on."""

    def test_unplay_paid_character_is_removed_on_switch_on(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        # Downtime on: the character gets paid
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)
        _attendance(session, char1, played=True, by=gm_user)
        _send_attendance_saved(session, [char1], gm_user)
        assert DowntimePointEntry.objects.filter(character=char1).count() == 1

        # Downtime goes off: un-play the character, the removal is held
        set_feature(club, "downtime", False)
        SessionAttendance.objects.filter(session=session, character=char1).update(played=False)
        _send_attendance_saved(session, [char1], gm_user)
        award = SessionAward.objects.get(session=session, character=char1)
        assert award.points == 3
        assert award.held_points == 0

        # Switch on: the held removal is paid
        turn_downtime_on(club)
        entries = DowntimePointEntry.objects.filter(character=char1).order_by("created")
        assert entries.count() == 2
        assert entries[0].delta == 3
        assert entries[1].delta == -3
        award.refresh_from_db()
        assert award.held_points is None

    def test_unplayed_then_replayed_nets_zero(self):
        club, gm_user, _, _ = _make_club_and_users()
        SessionSettings.objects.create(club=club, award_points=3)
        session = _make_session(club, gm_user)
        char1, _ = _make_characters(club, gm_user)
        # Downtime on: character played and paid
        _attendance(session, char1, played=True, by=gm_user)
        _send_attendance_saved(session, [char1], gm_user)
        assert DowntimePointEntry.objects.filter(character=char1).count() == 1

        # Downtime off: un-play then re-play
        set_feature(club, "downtime", False)
        SessionAttendance.objects.filter(session=session, character=char1).update(played=False)
        _send_attendance_saved(session, [char1], gm_user)
        SessionAttendance.objects.filter(session=session, character=char1).update(played=True)
        _send_attendance_saved(session, [char1], gm_user)
        award = SessionAward.objects.get(session=session, character=char1)
        assert award.points == 3
        assert award.held_points == 3

        # Switch on: delta = held(3) - points(3) = 0, nothing more paid
        turn_downtime_on(club)
        entries = DowntimePointEntry.objects.filter(character=char1)
        assert entries.count() == 1
        award.refresh_from_db()
        assert award.held_points is None
