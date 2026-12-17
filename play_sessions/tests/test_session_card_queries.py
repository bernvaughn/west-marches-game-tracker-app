"""Session cards read their data once per request (U562)."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import Club, Membership, User
from core import request_memo as rm
from play_sessions.last_session import latest_ended_session
from play_sessions.models import PlayerRSVP, PlaySession
from play_sessions.upcoming import upcoming_sessions

pytestmark = [pytest.mark.django_db, pytest.mark.story("U562")]


def _setup():
    club = Club.objects.create(name="Club", slug="club", timezone="UTC")
    user = User.objects.create_user(email="p@test.com", password="pass12345678")
    member = Membership.objects.create(user=user, club=club)
    now = timezone.now()
    session = PlaySession.objects.create(
        club=club, title="Next", starts_at=now + timedelta(days=2), ends_at=None
    )
    return club, member, session, now


def _in_request(view):
    return rm.RequestMemoMiddleware(view)(RequestFactory().get("/"))


def test_upcoming_sessions_reads_once_per_request():
    club, member, _session, now = _setup()
    counts = []

    def view(request):
        with CaptureQueriesContext(connection) as ctx:
            first = upcoming_sessions(club, now, member, 10)
            second = upcoming_sessions(club, now, member, 10)
        counts.append(len(ctx.captured_queries))
        assert first is second
        return None

    _in_request(view)
    assert counts == [1]


def test_latest_ended_session_reads_once_per_request():
    club, _member, _session, now = _setup()
    PlaySession.objects.create(
        club=club, title="Past", starts_at=now - timedelta(days=3), ends_at=None
    )
    counts = []

    def view(request):
        with CaptureQueriesContext(connection) as ctx:
            a = latest_ended_session(club, now)
            b = latest_ended_session(club, now)
        counts.append(len(ctx.captured_queries))
        assert a == b and a is not None
        return None

    _in_request(view)
    assert counts == [1]


def test_rsvp_written_between_two_reads_gives_the_new_answer():
    club, member, session, now = _setup()
    seen = []

    def view(request):
        before = upcoming_sessions(club, now, member, 10)
        PlayerRSVP.objects.create(session=session, member=member, answer="yes")
        after = upcoming_sessions(club, now, member, 10)
        seen.append((before["sessions"][0]["my_answer"], after["sessions"][0]["my_answer"]))
        return None

    _in_request(view)
    assert seen == [("none", "yes")]
