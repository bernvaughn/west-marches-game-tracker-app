"""Job function for sending session reminders (E5).

This module provides the send_reminders() function that runs periodically
to send reminders for upcoming play sessions.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.features import clubs_with_feature
from accounts.models import Membership
from mail.builders_sessions import build_reminder
from mail.jobs import register_job
from mail.models import (
    ClubMailSettings,
    EmailMessage,
    EmailPreference,
    NoticeSent,
    default_reminder_days,
)
from mail.service import queue_email
from play_sessions.models import PlayerRSVP, PlaySession


def send_reminders(now=None) -> None:
    """Send reminders for upcoming sessions, even when this run is late.

    Runs every minute via run_mail_jobs. For each session that has not started,
    only the tightest due window is sent (the smallest reminder day count whose
    window has opened). Larger windows that were missed are skipped. Deduplicates
    using NoticeSent. Sends to every member who has not answered "no" (and to
    not-answered members), whether or not they have a character.
    """
    now = now or timezone.now()

    for club in clubs_with_feature("sessions"):
        days = _reminder_days(club)
        if not days:
            continue
        sessions = PlaySession.objects.filter(
            club=club,
            cancelled=False,
            starts_at__gt=now,
            starts_at__lte=now + timedelta(days=max(days)),
        )
        for session in sessions:
            due = next((d for d in days if session.starts_at <= now + timedelta(days=d)), None)
            if due is not None:
                _send_session_reminder(club, session, due)


def _reminder_days(club) -> list[int]:
    """Return the club's reminder day counts, smallest first."""
    settings_obj = ClubMailSettings.objects.filter(club=club).first()
    days = (settings_obj.reminder_days if settings_obj else None) or default_reminder_days()
    return sorted({int(d) for d in days if int(d) > 0})


def _send_session_reminder(club, session: PlaySession, days: int) -> None:
    """Send reminder for a single session to all eligible members."""
    # Every club member is eligible unless they answered "no";
    # no character is required.
    memberships = Membership.objects.current().filter(club=club).distinct().select_related("user")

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
