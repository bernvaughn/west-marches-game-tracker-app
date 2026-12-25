"""Session emails show dates in the house order (U640)."""

from datetime import UTC, datetime, timedelta

import pytest

from accounts.models import Club
from mail.builders_sessions import OldSession, build_cancelled, build_changed, build_reminder
from play_sessions.models import PlaySession

pytestmark = pytest.mark.django_db

# 2027-01-17 03:00 UTC is Saturday 16 Jan 2027, 22:00 in New York.
START = datetime(2027, 1, 17, 3, 0, tzinfo=UTC)


@pytest.fixture
def session():
    club = Club.objects.create(name="Date Club", slug="date-club", timezone="America/New_York")
    return PlaySession.objects.create(
        club=club,
        title="Date Session",
        starts_at=START,
        ends_at=START + timedelta(hours=3),
        location="Tavern",
    )


def _assert_house_dates(text, html, expected):
    for body in (text, html):
        assert expected in body
        assert "January" not in body
        assert "Jan 16, 2027" not in body


@pytest.mark.story("U640")
def test_reminder_date_order(session):
    _, text, html = build_reminder(session.club, session, 1)
    _assert_house_dates(text, html, "Saturday, 16 Jan 2027")


@pytest.mark.story("U640")
def test_cancelled_date_order(session):
    _, text, html = build_cancelled(session.club, session)
    _assert_house_dates(text, html, "Saturday, 16 Jan 2027")


@pytest.mark.story("U640")
def test_changed_date_order(session):
    _, text, html = build_changed(
        session.club, session, OldSession(START - timedelta(days=1), None, "")
    )
    _assert_house_dates(text, html, "Saturday, 16 Jan 2027")
    _assert_house_dates(text, html, "Friday, 15 Jan 2027")


@pytest.mark.story("U640")
def test_time_has_the_zone_in_html_and_text(session):
    club = session.club
    old = START - timedelta(days=1)
    emails = [
        build_reminder(club, session, 1),
        build_cancelled(club, session),
        build_changed(club, session, OldSession(old, session.ends_at, session.location)),
    ]
    for _, text, html in emails:
        assert "10:00 PM EST - 1:00 AM EST" in text
        assert "10:00 PM EST - 1:00 AM EST" in html
    _, text, html = emails[2]
    assert "Start changed from Friday, 15 Jan 2027 at 10:00 PM EST" in html
    assert "Start changed from Friday, 15 Jan 2027 at 10:00 PM EST" in text
