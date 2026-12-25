"""Canceled and changed email wording: subject, first line and text/HTML parity."""

from datetime import UTC, datetime

import pytest

from accounts.models import Club
from mail.builders_sessions import OldSession, build_cancelled, build_changed
from mail.tests.wording import assert_same_words, first_line
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1532")]

START = datetime(2027, 1, 8, 0, 0, tzinfo=UTC)  # Thu 7 Jan, 7 PM in New York
OLD_START = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)  # Thu 31 Dec, 7 PM in New York


def _setup(location="The Rusty Anchor", reason=""):
    club = Club.objects.create(
        name="Harbor Lane Adventurers", slug="harbor-lane", timezone="America/New_York"
    )
    session = PlaySession.objects.create(
        club=club,
        title="The Sunken Vault",
        starts_at=START,
        location=location,
        cancel_reason=reason,
    )
    return club, session


def _check(text, html, has_location):
    assert_same_words(text, html)
    assert "Not specified" not in text + html
    assert ("Location" in text) == has_location
    assert ("Location" in html) == has_location


@pytest.mark.parametrize("location", ["The Rusty Anchor", ""])
@pytest.mark.parametrize("reason", ["", "The GM is ill."])
def test_canceled(location, reason):
    club, session = _setup(location, reason)
    subject, text, html = build_cancelled(club, session)
    _check(text, html, bool(location))
    assert subject == "Harbor Lane Adventurers: Thu 7 Jan, 7 PM – session canceled"
    assert first_line(text) == (
        "The Sunken Vault on Thursday, 7 Jan 2027 at 7:00 PM EST is canceled."
    )
    assert ("Reason: The GM is ill." in text) == bool(reason)


@pytest.mark.parametrize("location", ["The Rusty Anchor", ""])
def test_changed(location):
    club, session = _setup(location)
    subject, text, html = build_changed(
        club, session, OldSession(OLD_START, None, session.location)
    )
    _check(text, html, bool(location))
    assert subject == "Harbor Lane Adventurers: session moved to Thu 7 Jan, 7 PM"
    assert first_line(text) == "This session has changed:"
    assert "Start changed from Thursday, 31 Dec 2026 at 7:00 PM EST" in text
    assert "to Thursday, 7 Jan 2027 at 7:00 PM EST." in text
    assert "calendar feed" in text
