"""Invitation and welcome email wording: subject, first line and text/HTML parity."""

import pytest

from accounts import invites
from accounts.models import Club, User
from accounts.views.people import send_offer_email
from mail.builders import render_email
from mail.models import QueueResult
from mail.tests.wording import assert_same_words, first_line

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1533")]


@pytest.fixture
def club():
    return Club.objects.create(name="Harbor Lane Adventurers", slug="harbor-lane")


def _invite(rf, monkeypatch, club, display_name, **flags):
    inviter = User.objects.create_user(email="inviter@example.com", display_name=display_name)
    other = User.objects.create_user(email="invitee@example.com", display_name="Invitee")
    offer = invites.offer_by_email(club, other.email, created_by=inviter)
    for key, value in flags.items():
        setattr(offer, key, value)
    offer.save()
    request = rf.get("/")
    request.user = inviter
    request.club = club
    request._messages = type("M", (), {"add": lambda *a, **k: None})()
    sent = {}

    def fake_queue(**kwargs):
        sent.update(kwargs)
        return QueueResult(status="queued", message=None)

    monkeypatch.setattr("accounts.views.people.queue_email", fake_queue)
    send_offer_email(request, offer)
    return sent


CASES = [
    ({}, "You'll join as a player."),
    ({"is_game_master": True}, "You'll join as a game master."),
    ({"is_club_admin": True}, "You'll join as a club admin."),
    (
        {"is_club_admin": True, "is_game_master": True},
        "You'll join as a club admin and game master.",
    ),
]


@pytest.mark.parametrize(("flags", "sentence"), CASES)
def test_invitation_role_sentence(rf, monkeypatch, club, flags, sentence):
    message = _invite(rf, monkeypatch, club, "Ann", **flags)
    assert message["subject"] == "Harbor Lane Adventurers invited you to join"
    assert first_line(message["text"]) == (
        "Ann invited you to join Harbor Lane Adventurers on Downtime Market."
    )
    assert sentence in message["text"]
    assert sentence in message["html"]
    assert "See the invitation: http" in message["text"]
    assert_same_words(message["text"], message["html"])


def test_invitation_without_display_name(rf, monkeypatch, club):
    message = _invite(rf, monkeypatch, club, "")
    assert first_line(message["text"]) == (
        "Harbor Lane Adventurers invited you to join the club on Downtime Market."
    )
    for body in (message["text"], message["html"]):
        assert "Member" not in body
        assert "inviter@example.com" not in body
    assert_same_words(message["text"], message["html"])


def test_welcome_prints_link_once_and_labels_it(club):
    user = User.objects.create_user(email="new@example.com", display_name="New")
    context = {"club": club, "user": user, "welcome_link": "https://e/w", "subject": "Welcome"}
    subject, text, html = render_email("welcome", "welcome", context, club)
    assert first_line(text) == "Welcome to Harbor Lane Adventurers!"
    assert text.count("https://e/w") == 1
    assert "Set your password and sign in:" in text
    assert "Sign-in link" in html
    assert "Confirmation link" not in html
    assert_same_words(text, html)
