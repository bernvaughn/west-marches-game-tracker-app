"""Who gets the session reminder: members who said Yes or do not play are skipped."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import DoNotEmail, EmailMessage, EmailPreference
from mail.reminders import reminder_recipients, send_reminders
from play_sessions.models import PlayerRSVP, PlaySession, SessionTable
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1537")]


@pytest.fixture
def club():
    return Club.objects.create(name="Recipients", slug="recipients", timezone="UTC")


def _member(club, n, character=True):
    user = User.objects.create_user(
        email=f"r{n}@test.com", password="pass12345678", display_name=f"R{n}"
    )
    membership = Membership.objects.create(user=user, club=club)
    if character:
        Character.objects.create(club=club, owner=membership, name=f"Hero {n}")
    return membership


def _session(club, days=3):
    start = timezone.now() + timedelta(days=days)
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=start, ends_at=start + timedelta(hours=3)
    )


def _row(club, session, membership):
    return next(r for r in reminder_recipients(club, session) if r.membership == membership)


def _sent_to():
    return {m.user_id for m in EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)}


def test_yes_answer_gets_no_reminder(club):
    member = _member(club, 1)
    session = _session(club)
    PlayerRSVP.objects.create(
        session=session, member=member, answer=PlayerRSVP.Answer.YES, answered_by=member.user
    )
    assert _row(club, session, member).reason == "said_yes"
    send_reminders()
    assert _sent_to() == set()


def test_no_living_character_gets_no_reminder(club):
    none = _member(club, 1, character=False)
    dead = _member(club, 2, character=False)
    archived = _member(club, 3, character=False)
    Character.objects.create(club=club, owner=dead, name="Dead", died_on=timezone.now().date())
    Character.objects.create(club=club, owner=archived, name="Old", archived_at=timezone.now())
    session = _session(club)
    for member in (none, dead, archived):
        row = _row(club, session, member)
        assert (row.send, row.reason) == (False, "no_character")
    send_reminders()
    assert _sent_to() == set()


def test_host_without_character_gets_reminder_only_for_own_session(club):
    host = _member(club, 1, character=False)
    here = _session(club, days=3)
    elsewhere = _session(club, days=20)
    SessionTable.objects.create(session=here, gm=host.user)
    row = _row(club, here, host)
    assert (row.send, row.variant) == (True, "host")
    other = _row(club, elsewhere, host)
    assert (other.send, other.reason) == (False, "no_character")
    send_reminders()
    assert _sent_to() == {host.user_id}


def test_maybe_and_unanswered_get_reminder_once(club):
    maybe = _member(club, 1)
    silent = _member(club, 2)
    session = _session(club)
    PlayerRSVP.objects.create(
        session=session, member=maybe, answer=PlayerRSVP.Answer.MAYBE, answered_by=maybe.user
    )
    assert _row(club, session, maybe).variant == "ask"
    send_reminders()
    assert _sent_to() == {maybe.user_id, silent.user_id}
    send_reminders()
    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() == 2


def test_no_answer_skips_even_host(club):
    host = _member(club, 1)
    session = _session(club)
    SessionTable.objects.create(session=session, gm=host.user)
    PlayerRSVP.objects.create(
        session=session, member=host, answer=PlayerRSVP.Answer.NO, answered_by=host.user
    )
    assert _row(club, session, host).reason == "said_no"


def test_opted_out_host_gets_no_reminder(club):
    host = _member(club, 1, character=False)
    session = _session(club)
    SessionTable.objects.create(session=session, gm=host.user)
    EmailPreference.objects.create(
        membership=host, kind=EmailPreference.Kind.REMINDER, enabled=False
    )
    assert _row(club, session, host).reason == "opted_out"
    send_reminders()
    assert _sent_to() == set()


def test_suppressed_host_gets_no_reminder(club):
    host = _member(club, 1, character=False)
    session = _session(club)
    SessionTable.objects.create(session=session, gm=host.user)
    DoNotEmail.objects.create(address=host.user.email)
    assert _row(club, session, host).reason == "suppressed"
    send_reminders()
    assert _sent_to() == set()
