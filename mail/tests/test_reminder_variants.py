"""Session reminder versions: table host counts and the short note for Yes."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import ClubMailSettings, EmailMessage
from mail.reminders import reminder_recipients, send_reminders
from play_sessions.models import PlayerRSVP, PlaySession, SessionTable
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1543")]


@pytest.fixture
def club():
    return Club.objects.create(name="Variants", slug="variants", timezone="UTC")


def _member(club, n, character=True):
    user = User.objects.create_user(
        email=f"v{n}@test.com", password="pass12345678", display_name=f"V{n}"
    )
    membership = Membership.objects.create(user=user, club=club)
    if character:
        Character.objects.create(club=club, owner=membership, name=f"Hero {n}")
    return membership


def _session(club):
    start = timezone.now() + timedelta(days=3)
    return PlaySession.objects.create(
        club=club,
        title="Night",
        location="Hall",
        starts_at=start,
        ends_at=start + timedelta(hours=3),
    )


def _answer(session, member, answer):
    PlayerRSVP.objects.create(
        session=session, member=member, answer=answer, answered_by=member.user
    )


def _mail(member):
    return EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER, user=member.user)


def test_host_reminder_has_counts_and_no_buttons(club):
    host = _member(club, 0)
    session = _session(club)
    SessionTable.objects.create(session=session, gm=host.user, name="T1")
    _answer(session, _member(club, 1), PlayerRSVP.Answer.YES)
    _answer(session, _member(club, 2), PlayerRSVP.Answer.MAYBE)
    _answer(session, _member(club, 3), PlayerRSVP.Answer.NO)
    _member(club, 4)
    send_reminders()
    message = _mail(host).get()
    body, html = message.payload.text, message.payload.html
    for part in (message.subject, body, html):
        assert "are you coming" not in part.lower()
        assert "/mail/rsvp/" not in part
    assert "Yes: 1" in body
    assert "Maybe: 1" in body
    assert "No: 1" in body
    assert "Not answered: 1" in body
    assert f"/{club.slug}/sessions/{session.pk}" in body or f"/{session.pk}" in body
    assert "Hall" in body


def test_counts_leave_out_hosts_and_members_without_character(club):
    host = _member(club, 0)
    other_host = _member(club, 1)
    session = _session(club)
    SessionTable.objects.create(session=session, gm=host.user, name="T1")
    SessionTable.objects.create(session=session, gm=other_host.user, name="T2")
    _answer(session, other_host, PlayerRSVP.Answer.YES)
    _answer(session, _member(club, 2, character=False), PlayerRSVP.Answer.YES)
    _member(club, 3, character=False)
    send_reminders()
    body = _mail(host).get().payload.text
    assert "Yes: 0" in body
    assert "Not answered: 0" in body


def test_yes_note_setting(club):
    member = _member(club, 1)
    session = _session(club)
    _answer(session, member, PlayerRSVP.Answer.YES)
    send_reminders()
    assert not _mail(member).exists()
    ClubMailSettings.objects.create(club=club, yes_note=True)
    row = next(r for r in reminder_recipients(club, session) if r.membership == member)
    assert (row.send, row.variant) == (True, "note")
    send_reminders()
    send_reminders()
    message = _mail(member).get()
    assert "See you" in message.subject
    assert "Night" in message.subject
    assert "Change your answer" in message.payload.text


def test_yes_note_skips_member_without_character(club):
    member = _member(club, 1, character=False)
    session = _session(club)
    _answer(session, member, PlayerRSVP.Answer.YES)
    ClubMailSettings.objects.create(club=club, yes_note=True)
    send_reminders()
    assert not _mail(member).exists()


def test_ask_version_unchanged(club):
    member = _member(club, 1)
    _session(club)
    send_reminders()
    message = _mail(member).get()
    assert message.subject.endswith("are you coming?")
    assert "Are you coming?" in message.payload.text
    assert "/mail/rsvp/" in message.payload.text
