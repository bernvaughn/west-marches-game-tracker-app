"""U950: the cancellation email carries the reason; editing it sends no email."""

import pytest

from mail.models import EmailMessage
from mail.reminders import send_reminders
from mail.tests.test_reminders import (
    _enable_notice,
    _enable_reminder,
    _make_club_and_members,
    _make_session,
)
from play_sessions.services import cancel_session, set_cancel_reason

pytestmark = [pytest.mark.django_db, pytest.mark.story("U950")]


def _setup():
    data = _make_club_and_members("cr")
    session = _make_session(data["club"], data["admin_membership"], days_from_now=3)
    _enable_reminder(data["member1_membership"])
    _enable_notice(data["member1_membership"])
    send_reminders()
    return session


def test_cancel_email_has_reason_and_edit_sends_nothing():
    session = _setup()
    cancel_session(session, "I made two. <b>Look</b> for the other.")
    mails = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    assert mails.count() >= 1
    for mail in mails:
        assert "Reason: I made two. <b>Look</b> for the other." in mail.payload.text
        assert "&lt;b&gt;Look&lt;/b&gt;" in mail.payload.html
        assert "<b>Look</b>" not in mail.payload.html
    before = EmailMessage.objects.count()
    set_cancel_reason(session, "New reason")
    assert EmailMessage.objects.count() == before
