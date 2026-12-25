"""Reminder email wording: subject, first line and text/HTML parity."""

from datetime import UTC, datetime

import pytest

from accounts.models import Club, Membership, User
from mail.builders_sessions import build_reminder
from mail.tests.wording import assert_same_words, first_line
from play_sessions.models import PlayerRSVP, PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1518")]

START = datetime(2027, 1, 8, 0, 0, tzinfo=UTC)  # Thu 7 Jan, 7 PM in New York


def _setup(location="The Rusty Anchor"):
    club = Club.objects.create(
        name="Harbor Lane Adventurers", slug="harbor-lane", timezone="America/New_York"
    )
    user = User.objects.create_user(email="p@test.com", password="pass12345678", display_name="P")
    member = Membership.objects.create(user=user, club=club)
    session = PlaySession.objects.create(
        club=club, title="The Sunken Vault", starts_at=START, location=location
    )
    return club, session, member


def _build(club, session, member):
    subject, text, html = build_reminder(club, session, 3, membership=member)
    assert_same_words(text, html)
    assert "This reminder was sent" not in text + html
    assert "Not specified" not in text + html
    assert "These links work until the session starts." in text
    assert "These links work until the session starts." in html
    return subject, text, html


def test_no_answer():
    subject, text, _ = _build(*_setup())
    assert subject == "Harbor Lane Adventurers: Thu 7 Jan, 7 PM – are you coming?"
    assert first_line(text) == "The Sunken Vault"
    assert "Are you coming?" in text
    assert text.index("Date:") < text.index("Location:") < text.index("Are you coming?")


@pytest.mark.parametrize("answer", ["yes", "maybe"])
def test_answered(answer):
    club, session, member = _setup()
    PlayerRSVP.objects.create(session=session, member=member, answer=answer)
    subject, text, _ = _build(club, session, member)
    assert subject == f"Harbor Lane Adventurers: Thu 7 Jan, 7 PM – you said {answer}"
    assert first_line(text) == "The Sunken Vault"


def test_no_location():
    subject, text, html = _build(*_setup(location=""))
    assert "Location" not in text
    assert "Location" not in html
    assert first_line(text) == "The Sunken Vault"
    assert subject.endswith("are you coming?")
