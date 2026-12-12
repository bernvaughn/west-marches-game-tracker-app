"""Job function for sending session reminders (E5).

This module provides the send_reminders() function that runs periodically
to send reminders for upcoming play sessions.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.features import clubs_with_feature, feature_enabled
from accounts.models import Membership
from mail.builders_sessions import build_reminder
from mail.jobs import register_job
from mail.models import ClubMailSettings, EmailMessage, EmailPreference, NoticeSent
from mail.service import queue_email
from play_sessions.models import PlayerRSVP, PlaySession


def send_reminders() -> None:
    """Send reminders for sessions starting in the configured reminder windows.

    Runs every minute via run_mail_jobs. Deduplicates using NoticeSent.
    Sends to every member who has not answered "no" (and to not-answered
    members), whether or not they have a character.
    """
    now = timezone.now()

    for club in clubs_with_feature("sessions"):
        # Skip clubs where sessions is off
        if not feature_enabled(club, "sessions"):
            continue
        settings_obj = ClubMailSettings.objects.filter(club=club).first()
        if settings_obj is None:
            continue
        reminder_days = settings_obj.reminder_days or [3]

        for days in reminder_days:
            _send_reminders_for_days(club, days, now)


def _send_reminders_for_days(club, days: int, now) -> None:
    """Send reminders for a specific days-before value."""
    window_start = now + timedelta(days=days) - timedelta(minutes=1)
    window_end = now + timedelta(days=days) + timedelta(minutes=1)

    sessions = PlaySession.objects.filter(
        club=club,
        cancelled=False,
        starts_at__gte=window_start,
        starts_at__lt=window_end,
    )

    for session in sessions:
        _send_session_reminder(club, session, days)


def _send_session_reminder(club, session: PlaySession, days: int) -> None:
    """Send reminder for a single session to all eligible members."""
    # Every club member is eligible unless they answered "no";
    # no character is required.
    memberships = Membership.objects.filter(club=club).distinct().select_related("user")

    for membership in memberships:
        # Skip if the member answered "no"
        if _member_said_no(membership, session):
            continue

        # Skip if opted out of reminders
        if _is_opted_out(membership, EmailPreference.Kind.REMINDER):
            continue

        user = membership.user
        key = f"{session.id}:{days}"

        # Check dedupe
        if NoticeSent.objects.filter(kind=NoticeSent.Kind.REMINDER, key=key, user=user).exists():
            continue

        # Check if email is suppressed
        if _is_suppressed(user.email):
            continue

        # Build email (per-member context so the one-click token carries the member)
        subject, text, html = build_reminder(club, session, days, membership=membership)

        # Queue the email
        result = queue_email(
            kind=EmailMessage.Kind.REMINDER,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )

        # On success, record NoticeSent
        if result.status == "queued" and result.message:
            with transaction.atomic():
                NoticeSent.objects.create(
                    kind=NoticeSent.Kind.REMINDER,
                    key=key,
                    user=user,
                )


def _member_said_no(membership: Membership, session: PlaySession) -> bool:
    """Return True if this member has answered "no" to the session."""
    return PlayerRSVP.objects.filter(
        session=session, member=membership, answer=PlayerRSVP.Answer.NO
    ).exists()


def _is_opted_out(membership: Membership, kind: str) -> bool:
    """Check if the member has opted out of a given email kind."""
    pref = EmailPreference.objects.filter(membership=membership, kind=kind).first()
    return pref is not None and pref.enabled is False


def _is_suppressed(email: str) -> bool:
    """Check if an email is suppressed (do-not-email or .invalid)."""
    normalized = email.strip().lower()
    if normalized.endswith(".invalid"):
        return True
    from mail.models import DoNotEmail

    return DoNotEmail.objects.filter(address=normalized).exists()


# Register the job
register_job("send_reminders", send_reminders)
