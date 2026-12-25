"""Email sending logic for Resend backend.

This module handles the actual sending of queued emails, retry logic,
and payload cleanup.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from functools import partial

import httpx
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .feature_gate import blocked_feature
from .models import EmailMessage, EmailPayload
from .tasks import send_message_task

logger = logging.getLogger(__name__)


def _drop_if_feature_off(message: EmailMessage) -> bool:
    """Drop a queued message whose feature is off, or any message in demo mode.

    Sets status FAILED, last_error="feature_off: <key>", next_attempt_at=None,
    deletes the payload, and logs an INFO line. Returns True if dropped.
    """
    off_feature = blocked_feature(message.kind, message.club)
    if off_feature is None:
        return False

    logger.info(
        "mail dropped: feature off kind=%s club=%s feature=%s",
        message.kind,
        message.club.slug if message.club else None,
        off_feature,
    )

    message.status = EmailMessage.Status.FAILED
    message.last_error = f"feature_off: {off_feature}"
    message.next_attempt_at = None
    message.save(update_fields=["status", "last_error", "next_attempt_at"])
    try:
        message.payload.delete()
    except EmailPayload.DoesNotExist:
        pass

    return True


# Backoff schedule in minutes: 1, 5, 30
BACKOFF_MINUTES = [1, 5, 30]
MAX_ATTEMPTS = 4
CLAIM_MINUTES = 5


@dataclass
class SendResult:
    """Result of a synchronous send attempt.

    Attributes:
        ok: True if the send was accepted by Resend.
        provider_id: Resend message ID on success, empty string on failure.
        error: Concrete error message on failure, empty string on success.
        busy: True if another sender holds the message and nothing was posted.
    """

    ok: bool
    provider_id: str
    error: str
    busy: bool = False


def _claimable_q(now) -> Q:
    """Rows a sender may claim: queued, or sending with an expired or missing claim."""
    return Q(status=EmailMessage.Status.QUEUED) | (
        Q(status=EmailMessage.Status.SENDING)
        & (Q(claimed_until__isnull=True) | Q(claimed_until__lte=now))
    )


def claim_message(message: EmailMessage) -> bool:
    """Claim a message for sending with one atomic UPDATE.

    Returns True only for the one sender whose UPDATE matched the row. The claim
    lasts CLAIM_MINUTES; after that another sender may take the row.
    """
    now = timezone.now()
    count = EmailMessage.objects.filter(_claimable_q(now), pk=message.pk).update(
        status=EmailMessage.Status.SENDING,
        claimed_until=now + timedelta(minutes=CLAIM_MINUTES),
        attempts=F("attempts") + 1,
    )
    if count != 1:
        return False
    message.refresh_from_db(fields=["status", "claimed_until", "attempts"])
    return True


def _post_to_resend(message: EmailMessage, payload: EmailPayload, api_key: str) -> SendResult:
    """Post one email to Resend with an idempotency key. Never raises."""
    request_payload = {
        "from": getattr(settings, "EMAIL_FROM", "noreply@localhost"),
        "to": [message.to_address],
        "subject": message.subject,
    }
    if payload.reply_to:
        request_payload["reply_to"] = [payload.reply_to]
    request_payload["text"] = payload.text
    if payload.html:
        request_payload["html"] = payload.html

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Idempotency-Key": f"email-message-{message.pk}",
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                "https://api.resend.com/emails",
                json=request_payload,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
            return SendResult(ok=True, provider_id=data.get("id", ""), error="")
    except httpx.HTTPStatusError as e:
        error_text = e.response.text[:200]
        return SendResult(
            ok=False, provider_id="", error=f"http_{e.response.status_code}: {error_text}"
        )
    except httpx.RequestError as e:
        return SendResult(ok=False, provider_id="", error=f"network: {type(e).__name__}")
    except Exception as e:
        return SendResult(ok=False, provider_id="", error=f"error: {type(e).__name__}")


def _console_send(message: EmailMessage, payload: EmailPayload) -> SendResult:
    """Write one email through Django's mailer (the console backend in DEBUG)."""
    from django.core.mail import EmailMessage as DjangoEmail

    try:
        DjangoEmail(
            subject=message.subject,
            body=payload.text,
            from_email=getattr(settings, "EMAIL_FROM", "noreply@localhost"),
            to=[message.to_address],
            reply_to=[payload.reply_to] if payload.reply_to else None,
        ).send()
    except Exception as e:
        return SendResult(ok=False, provider_id="", error=f"error: {type(e).__name__}")
    return SendResult(ok=True, provider_id="console", error="")


def send_now(message: EmailMessage) -> SendResult:
    """Attempt one synchronous Resend send and return a definite result.

    Claims the message first, so a row that another sender holds is not posted
    (the result has busy=True). The caller decides the final status: on success
    the row stays SENDING; on failure the claim is released and the row is QUEUED.

    Args:
        message: The EmailMessage to send.

    Returns:
        SendResult with ok, provider_id (on success), or error (on failure).
    """
    # Refresh from DB to get latest state
    message.refresh_from_db()

    if message.status == EmailMessage.Status.SENT:
        return SendResult(ok=True, provider_id=message.provider_id, error="")

    if message.status == EmailMessage.Status.FAILED:
        return SendResult(
            ok=False,
            provider_id="",
            error=message.last_error or "already failed",
        )

    # Drop if feature is off (only for messages that can still be sent)
    off_feature = blocked_feature(message.kind, message.club)
    if off_feature is not None:
        _drop_if_feature_off(message)
        return SendResult(ok=False, provider_id="", error=f"feature_off: {off_feature}")

    # Get the payload
    try:
        payload = message.payload
    except EmailPayload.DoesNotExist:
        return SendResult(
            ok=False,
            provider_id="",
            error="no_payload: Email payload not found",
        )

    # Check RESEND_API_KEY
    api_key = getattr(settings, "RESEND_API_KEY", "")
    if not api_key and settings.DEBUG:
        if not claim_message(message):
            return SendResult(
                ok=False,
                provider_id="",
                error="busy: another sender is sending this email",
                busy=True,
            )
        result = _console_send(message, payload)
        if not result.ok:
            message.status = EmailMessage.Status.QUEUED
            message.claimed_until = None
            message.save(update_fields=["status", "claimed_until"])
        return result
    if not api_key:
        return SendResult(
            ok=False,
            provider_id="",
            error="no_key: RESEND_API_KEY not configured",
        )

    if not claim_message(message):
        return SendResult(
            ok=False,
            provider_id="",
            error="busy: another sender is sending this email",
            busy=True,
        )

    result = _post_to_resend(message, payload, api_key)
    if not result.ok:
        # Release the claim so the worker can retry; the attempt stays counted.
        message.status = EmailMessage.Status.QUEUED
        message.claimed_until = None
        message.save(update_fields=["status", "claimed_until"])
    return result


def schedule_send(message: EmailMessage) -> None:
    """Enqueue the send task on commit for the configured TASKS backend."""
    transaction.on_commit(partial(send_message_task.enqueue, message.pk))


def send_message(message: EmailMessage) -> None:
    """Send a single email message via Resend API.

    Updates the message status and handles retries on failure.
    Deletes the payload after send (success or final failure).
    """
    # Refresh from DB to get latest state
    message.refresh_from_db()

    if message.status == EmailMessage.Status.SENT:
        return

    if message.status == EmailMessage.Status.FAILED:
        return

    # Drop if feature is off (only for messages that can still be sent)
    off_feature = blocked_feature(message.kind, message.club)
    if off_feature is not None:
        _drop_if_feature_off(message)
        return

    if not claim_message(message):
        return

    # Get the payload
    try:
        payload = message.payload
    except EmailPayload.DoesNotExist:
        message.status = EmailMessage.Status.FAILED
        message.last_error = "no_payload: Email payload not found"
        message.claimed_until = None
        message.save(update_fields=["status", "last_error", "claimed_until"])
        return

    # Build Resend API request
    api_key = getattr(settings, "RESEND_API_KEY", "")
    console = not api_key and settings.DEBUG
    if not api_key and not console:
        # Missing API key is a permanent failure, not retryable
        message.status = EmailMessage.Status.FAILED
        message.last_error = "no_key: RESEND_API_KEY not configured"
        message.next_attempt_at = None
        message.claimed_until = None
        message.save(update_fields=["status", "last_error", "next_attempt_at", "claimed_until"])
        # Delete payload after permanent failure
        try:
            message.payload.delete()
        except EmailPayload.DoesNotExist:
            pass
        return

    result = (
        _console_send(message, payload) if console else _post_to_resend(message, payload, api_key)
    )
    if not result.ok:
        _handle_failure(message, result.error)
        return

    message.status = EmailMessage.Status.SENT
    message.provider_id = result.provider_id
    message.sent_at = timezone.now()
    message.last_error = ""
    message.next_attempt_at = None
    message.claimed_until = None
    message.save(
        update_fields=[
            "status",
            "provider_id",
            "sent_at",
            "last_error",
            "next_attempt_at",
            "claimed_until",
        ]
    )
    # Delete payload after successful send. Local console mail keeps its text readable.
    if not console:
        payload.delete()


def _handle_failure(message: EmailMessage, error: str) -> None:
    """Handle a send failure: record error, schedule retry or mark failed."""
    # Truncate error to 200 chars
    if len(error) > 200:
        error = error[:200]

    message.last_error = error

    if message.attempts >= MAX_ATTEMPTS:
        # No more retries
        message.status = EmailMessage.Status.FAILED
        message.next_attempt_at = None
        message.claimed_until = None
        message.save(update_fields=["status", "last_error", "next_attempt_at", "claimed_until"])
        # Delete payload after final failure
        try:
            message.payload.delete()
        except EmailPayload.DoesNotExist:
            pass
    else:
        # Schedule retry
        idx = message.attempts - 1
        if idx < len(BACKOFF_MINUTES):
            backoff_minutes = BACKOFF_MINUTES[idx]
        else:
            backoff_minutes = BACKOFF_MINUTES[-1]
        message.next_attempt_at = timezone.now() + timedelta(minutes=backoff_minutes)
        message.status = EmailMessage.Status.QUEUED
        message.claimed_until = None
        message.save(update_fields=["status", "last_error", "next_attempt_at", "claimed_until"])
        # Keep payload for retry


def send_due_messages() -> tuple[int, int]:
    """Send all due messages.

    Returns (sent_count, failed_count).
    """
    now = timezone.now()
    due_messages = (
        EmailMessage.objects.filter(_claimable_q(now))
        .filter(Q(next_attempt_at__lte=now) | Q(next_attempt_at__isnull=True))
        .select_related("payload")
    )

    sent = 0
    failed = 0

    for message in due_messages:
        send_message(message)
        message.refresh_from_db()
        if message.status == EmailMessage.Status.SENT:
            sent += 1
        elif message.status == EmailMessage.Status.FAILED:
            failed += 1

    return sent, failed


def delete_expired_payloads() -> int:
    """Delete payloads for messages that are not SENT and have expired.

    Returns the number of deleted payloads.
    """
    now = timezone.now()
    # Find payloads where message is not SENT and payload has expired
    expired_payloads = EmailPayload.objects.filter(
        expires_at__lt=now,
    ).select_related("message")

    deleted = 0
    for payload in expired_payloads:
        if payload.message.status != EmailMessage.Status.SENT:
            payload.delete()
            deleted += 1

    return deleted
