"""Tests for email claims, idempotency keys and the 1, 5, 30 minute retries."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.utils import timezone

from mail.models import EmailMessage, EmailPayload
from mail.sending import (
    BACKOFF_MINUTES,
    claim_message,
    send_due_messages,
    send_message,
    send_now,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U443")]


def _make(club, **kwargs):
    message = EmailMessage.objects.create(
        club=club,
        kind="welcome",
        to_address="to@test.com",
        subject="Test",
        **kwargs,
    )
    EmailPayload.objects.create(
        message=message, text="Hello", expires_at=timezone.now() + timedelta(hours=1)
    )
    return message


def _client(mock_client_class, fail=False):
    client = MagicMock()
    mock_client_class.return_value.__enter__.return_value = client
    if fail:
        response = MagicMock(status_code=500, text="boom")
        client.post.side_effect = httpx.HTTPStatusError(
            "500", request=MagicMock(), response=response
        )
    else:
        response = MagicMock()
        response.json.return_value = {"id": "msg_1"}
        client.post.return_value = response
    return client


@pytest.fixture(autouse=True)
def _mail_settings(settings):
    settings.RESEND_API_KEY = "test_key"
    settings.EMAIL_FROM = "from@test.com"


def test_claim_twice_second_fails(club):
    message = _make(club)
    assert claim_message(message) is True
    assert message.attempts == 1
    assert message.status == EmailMessage.Status.SENDING
    assert message.claimed_until > timezone.now()
    assert claim_message(EmailMessage.objects.get(pk=message.pk)) is False
    message.refresh_from_db()
    assert message.attempts == 1


@pytest.mark.parametrize("claimed_until", [None, "past"])
def test_expired_or_missing_claim_can_be_taken(club, claimed_until):
    when = timezone.now() - timedelta(minutes=1) if claimed_until else None
    message = _make(club, status=EmailMessage.Status.SENDING, claimed_until=when)
    assert claim_message(message) is True
    assert message.attempts == 1
    assert message.claimed_until > timezone.now()


@pytest.mark.parametrize("status", [EmailMessage.Status.SENT, EmailMessage.Status.FAILED])
def test_finished_rows_cannot_be_claimed(club, status):
    message = _make(club, status=status)
    assert claim_message(message) is False


def _held(club):
    return _make(
        club,
        status=EmailMessage.Status.SENDING,
        attempts=1,
        claimed_until=timezone.now() + timedelta(minutes=3),
    )


def test_send_message_on_held_row_posts_nothing(club):
    message = _held(club)
    with patch("httpx.Client") as cls:
        client = _client(cls)
        send_message(message)
    client.post.assert_not_called()
    message.refresh_from_db()
    assert message.status == EmailMessage.Status.SENDING
    assert message.attempts == 1


def test_send_due_messages_skips_held_row(club):
    held = _held(club)
    free = _make(club)
    with patch("httpx.Client") as cls:
        client = _client(cls)
        sent, failed = send_due_messages()
    assert (sent, failed) == (1, 0)
    assert client.post.call_count == 1
    held.refresh_from_db()
    free.refresh_from_db()
    assert held.status == EmailMessage.Status.SENDING
    assert free.status == EmailMessage.Status.SENT


def test_retries_after_1_5_30_minutes_then_failed(club):
    message = _make(club)
    expected = BACKOFF_MINUTES
    with patch("httpx.Client") as cls:
        _client(cls, fail=True)
        for n in range(1, 5):
            before = timezone.now()
            send_message(message)
            message.refresh_from_db()
            assert message.attempts == n
            assert message.claimed_until is None
            if n < 4:
                assert message.status == EmailMessage.Status.QUEUED
                delta = message.next_attempt_at - before
                assert timedelta(minutes=expected[n - 1]) <= delta
                assert delta < timedelta(minutes=expected[n - 1], seconds=30)
                message.next_attempt_at = timezone.now() - timedelta(seconds=1)
                message.save(update_fields=["next_attempt_at"])
    assert message.status == EmailMessage.Status.FAILED
    assert message.next_attempt_at is None
    assert not EmailPayload.objects.filter(message=message).exists()


def test_post_carries_idempotency_key(club):
    message = _make(club)
    other = _make(club)
    with patch("httpx.Client") as cls:
        client = _client(cls)
        send_message(message)
        send_now(other)
    keys = [c.kwargs["headers"]["Idempotency-Key"] for c in client.post.call_args_list]
    assert keys == [f"email-message-{message.pk}", f"email-message-{other.pk}"]


def test_send_now_on_held_row_is_busy(club):
    message = _held(club)
    with patch("httpx.Client") as cls:
        client = _client(cls)
        result = send_now(message)
    assert result.busy is True
    assert result.ok is False
    client.post.assert_not_called()


def test_send_now_failure_releases_claim(club):
    message = _make(club)
    with patch("httpx.Client") as cls:
        _client(cls, fail=True)
        result = send_now(message)
    assert result.ok is False
    assert result.busy is False
    message.refresh_from_db()
    assert message.status == EmailMessage.Status.QUEUED
    assert message.claimed_until is None
    assert message.attempts == 1


@pytest.mark.django_db
def test_test_email_view_busy_shows_info_not_error(club_admin, login, club, settings):
    from django.contrib.messages import get_messages
    from django.core.cache import caches
    from django.urls import reverse

    from mail.models import ClubMailSettings
    from mail.sending import SendResult

    caches["default"].clear()
    settings.MAIL_ENABLED = True
    ClubMailSettings.objects.create(club=club, contact_email="club@test.com")
    c = login(club_admin)
    c.force_login(club_admin)
    busy = SendResult(ok=False, provider_id="", error="busy: x", busy=True)
    with patch("mail.views.test_email.send_now", return_value=busy):
        r = c.post(
            reverse("mail:test_email", args=[club.slug]),
            {"recipient": club_admin.memberships.get(club=club).id},
            follow=True,
        )
    assert r.status_code == 200
    texts = [str(m) for m in get_messages(r.wsgi_request)]
    assert any("is already being sent" in t for t in texts)
    msg = EmailMessage.objects.get(club=club, kind="test")
    assert msg.last_error == ""
