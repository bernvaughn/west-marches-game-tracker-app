"""U345: no email of any kind in demo mode."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from mail.feature_gate import blocked_feature
from mail.models import EmailMessage, EmailPayload
from mail.sending import send_due_messages, send_message, send_now
from mail.service import queue_email

pytestmark = [pytest.mark.story("U345"), pytest.mark.django_db]

ALL_KINDS = [*EmailMessage.Kind.values, "test"]


def _queued_row(club, kind):
    message = EmailMessage.objects.create(
        club=club,
        kind=kind,
        to_address="player@example.com",
        subject="Hi",
        status=EmailMessage.Status.QUEUED,
    )
    EmailPayload.objects.create(
        message=message, text="Hi", html="", expires_at=timezone.now() + timedelta(hours=1)
    )
    return message


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_gate_blocks_every_kind_in_demo_mode(kind, club, settings):
    settings.DEMO_MODE = True
    assert blocked_feature(kind, club) == "demo"
    assert blocked_feature(kind, None) == "demo"


@pytest.mark.parametrize("mail_enabled", [True, False])
@pytest.mark.parametrize("kind", ALL_KINDS)
def test_queue_refuses_every_kind_and_writes_nothing(kind, mail_enabled, club, settings):
    settings.DEMO_MODE = True
    settings.MAIL_ENABLED = mail_enabled
    result = queue_email(kind, "player@example.com", club, "Hi", "Hi")
    assert result.status == "refused"
    assert result.message is None
    assert EmailMessage.objects.count() == 0
    assert EmailPayload.objects.count() == 0


@pytest.mark.parametrize("kind", ["reminder", "welcome"])
def test_send_paths_drop_rows_queued_before_the_switch(kind, club, settings):
    settings.RESEND_API_KEY = "key"
    settings.DEMO_MODE = True
    rows = [_queued_row(club, kind) for _ in range(3)]
    with patch("httpx.Client") as client:
        send_due_messages()
        send_message(rows[1])
        send_now(rows[2])
        client.assert_not_called()
    for row in rows:
        row.refresh_from_db()
        assert row.status == EmailMessage.Status.FAILED
        assert row.last_error == "feature_off: demo"
        assert not EmailPayload.objects.filter(message=row).exists()


def test_demo_off_changes_nothing(club, settings):
    settings.DEMO_MODE = False
    settings.MAIL_ENABLED = True
    for kind in ["welcome", "password_reset", "email_change", "test", "unsubscribe"]:
        assert blocked_feature(kind, club) is None
    with patch("mail.dispatch.after_queue"):
        result = queue_email("welcome", "player@example.com", club, "Hi", "Hi")
    assert result.status == "queued"
