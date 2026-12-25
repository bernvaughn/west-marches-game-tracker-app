"""Job function for sending session reminders (E5).

This module provides the send_reminders() function that runs periodically
to send reminders for upcoming play sessions.
"""

from dataclasses import dataclass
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
from play_sessions.models import PlayerRSVP, PlaySession, SessionTable
from player_characters.models import Character


def send_reminders(now=None) -> None:
    """Send reminders for upcoming sessions, even when this run is late.

    Runs every minute via run_mail_jobs. For each session that has not started,
    only the tightest due window is sent (the smallest reminder day count whose
    window has opened). Larger windows that were missed are skipped. Deduplicates
    using NoticeSent. Recipients come from reminder_recipients().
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
    days = settings_obj.reminder_days if settings_obj else None
    if days is None:
        days = default_reminder_days()
    return sorted({int(d) for d in days if int(d) > 0})


@dataclass(frozen=True)
class ReminderRecipient:
    """One current member and whether the session reminder goes to them."""

    membership: Membership
    send: bool
    variant: str  # "host", "ask" or "note"; empty when the member is skipped
    reason: str  # why the member is skipped; empty when sent


def _reminder_facts(club, session: PlaySession):
    """Return current memberships, answers by member id, host user ids, living-owner ids."""
    memberships = Membership.objects.current().filter(club=club).distinct().select_related("user")
    answers = dict(PlayerRSVP.objects.filter(session=session).values_list("member_id", "answer"))
    host_ids = set(
        SessionTable.objects.filter(session=session, gm__isnull=False).values_list(
            "gm_id", flat=True
        )
    )
    owner_ids = set(
        Character.objects.filter(
            club=club, died_on__isnull=True, archived_at__isnull=True, owner__isnull=False
        ).values_list("owner_id", flat=True)
    )
    return memberships, answers, host_ids, owner_ids


def reminder_counts(club, session: PlaySession) -> dict[str, int]:
    """Count answers of players: current members with a living character who run no table."""
    memberships, answers, host_ids, owner_ids = _reminder_facts(club, session)
    counts = {"yes": 0, "maybe": 0, "no": 0, "none": 0}
    for membership in memberships:
        if membership.user_id in host_ids or membership.id not in owner_ids:
            continue
        counts[answers.get(membership.id) or "none"] += 1
    return counts


def reminder_recipients(club, session: PlaySession) -> list[ReminderRecipient]:
    """Return one row per current member with the reminder decision.

    Rules, in order: No skips; opt-out or a suppressed address skips; a host of a
    table at this session sends (host); Yes skips, or sends a short note (note) when the
    club turned on yes_note and the member has a living character; no living character
    skips; anyone else sends (ask). A Maybe answer still gets the reminder.
    """
    memberships, answers, host_ids, owner_ids = _reminder_facts(club, session)
    mail_settings = ClubMailSettings.objects.filter(club=club).first()
    yes_note = bool(mail_settings and mail_settings.yes_note)

    rows = []
    for membership in memberships:
        answer = answers.get(membership.id)
        if answer == PlayerRSVP.Answer.NO:
            row = ("", "said_no")
        elif _is_opted_out(membership, EmailPreference.Kind.REMINDER):
            row = ("", "opted_out")
        elif _is_suppressed(membership.user.email):
            row = ("", "suppressed")
        elif membership.user_id in host_ids:
            row = ("host", "")
        elif answer == PlayerRSVP.Answer.YES:
            if yes_note and membership.id in owner_ids:
                row = ("note", "")
            else:
                row = ("", "said_yes")
        elif membership.id not in owner_ids:
            row = ("", "no_character")
        else:
            row = ("ask", "")
        rows.append(ReminderRecipient(membership, bool(row[0]), row[0], row[1]))
    return rows


def _send_session_reminder(club, session: PlaySession, days: int) -> None:
    """Send reminder for a single session to the members who should get it."""
    key = f"{session.id}:{days}"
    counts = None

    for row in reminder_recipients(club, session):
        if not row.send:
            continue
        membership = row.membership
        user = membership.user

        # Check dedupe
        if NoticeSent.objects.filter(kind=NoticeSent.Kind.REMINDER, key=key, user=user).exists():
            continue

        # Build email (per-member context so the one-click token carries the member)
        if row.variant == "host" and counts is None:
            counts = reminder_counts(club, session)
        subject, text, html = build_reminder(
            club, session, days, membership=membership, variant=row.variant, counts=counts
        )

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
