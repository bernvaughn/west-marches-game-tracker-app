"""U1460: undoing a cancel emails the people who got the cancel email."""

import pytest
from django.utils import timezone

from accounts.models import Membership
from mail.models import EmailMessage, EmailPreference
from mail.reminders import send_reminders
from mail.tests.test_reminders import (
    _enable_notice,
    _enable_reminder,
    _make_club_and_members,
    _make_session,
)
from play_sessions.services import cancel_session, uncancel_session

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1460")]


def _setup(suffix):
    data = _make_club_and_members(suffix)
    session = _make_session(data["club"], data["admin_membership"], days_from_now=3)
    _enable_reminder(data["member1_membership"])
    _enable_notice(data["member1_membership"])
    send_reminders()
    return data, session


def _recipients(kind):
    return {m.user for m in EmailMessage.objects.filter(kind=kind)}


def test_back_on_goes_to_the_cancel_recipients():
    _data, session = _setup("bo1")
    cancel_session(session)
    cancelled = _recipients(EmailMessage.Kind.CANCEL)
    assert cancelled
    uncancel_session(session)
    back = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert {m.user for m in back} == cancelled
    assert all("back on" in m.subject.lower() for m in back)


def test_opted_out_member_gets_no_back_on():
    data, session = _setup("bo2")
    cancel_session(session)
    EmailPreference.objects.filter(
        membership=data["member1_membership"], kind=EmailPreference.Kind.NOTICE
    ).update(enabled=False)
    uncancel_session(session)
    back = _recipients(EmailMessage.Kind.CHANGE)
    assert data["member1_membership"].user not in back


def test_deactivated_member_gets_no_back_on():
    data, session = _setup("bo3")
    cancel_session(session)
    Membership.objects.filter(pk=data["member1_membership"].pk).update(
        deactivated_at=timezone.now()
    )
    uncancel_session(session)
    assert data["member1_membership"].user not in _recipients(EmailMessage.Kind.CHANGE)


def test_cancel_undo_cancel_emails_twice():
    _data, session = _setup("bo4")
    cancel_session(session)
    first = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL).count()
    uncancel_session(session)
    cancel_session(session)
    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL).count() == 2 * first


def test_undo_with_no_cancel_email_sends_nothing():
    _data, session = _setup("bo5")
    session.cancelled = True
    session.save()
    from mail.models import NoticeSent

    NoticeSent.objects.all().delete()
    before = EmailMessage.objects.count()
    uncancel_session(session)
    assert EmailMessage.objects.count() == before
