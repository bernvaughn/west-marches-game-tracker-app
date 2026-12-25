"""Hooks for session reminders and cancel/change notices (E5).

Registers the admin nav entry, signal receivers, and ensures the job is registered.
"""

from django.conf import settings
from django.db.models.signals import post_save, pre_save

from accounts.apps import is_admin
from accounts.features import feature_enabled
from accounts.navigation import register as nav_register
from accounts.ratelimit import check_fixed_window


def _nav_check(request):
    """Show Reminders nav entry only for admins when sessions is on."""
    club = getattr(request, "club", None)
    if club is None:
        return False
    return is_admin(request) and feature_enabled(club, "sessions")


def register():
    """Register nav entry, signals, and ensure job is imported."""
    # Nav entry in mail group
    nav_register(
        group="mail",
        label="Reminders",
        url_name="mail:reminder_settings",
        icon="bell",
        check=_nav_check,
        order=55,
    )

    # Ensure the job is registered
    import mail.reminders  # noqa: F401

    # Connect signals
    pre_save.connect(
        _capture_old_session_state,
        sender="play_sessions.PlaySession",
        dispatch_uid="mail_capture_old_session",
    )
    post_save.connect(
        _send_session_notices,
        sender="play_sessions.PlaySession",
        dispatch_uid="mail_send_session_notices",
    )


def _capture_old_session_state(sender, instance, **kwargs):
    """Capture old cancelled and starts_at values before save."""
    if instance.pk is None:
        # New instance, nothing to capture
        instance._mail_old_cancelled = False
        instance._mail_old_starts_at = None
        return

    try:
        old = sender.objects.get(pk=instance.pk)
        instance._mail_old_cancelled = old.cancelled
        instance._mail_old_starts_at = old.starts_at
    except sender.DoesNotExist:
        instance._mail_old_cancelled = False
        instance._mail_old_starts_at = None


def _send_session_notices(sender, instance, created, **kwargs):
    """Send cancel/change notices after session save."""
    if created:
        return  # No notices on creation

    club = instance.club
    # Skip if sessions feature is off for this club
    if not feature_enabled(club, "sessions"):
        return

    old_cancelled = getattr(instance, "_mail_old_cancelled", False)
    old_starts_at = getattr(instance, "_mail_old_starts_at", None)

    # Cancelled: False -> True
    if not old_cancelled and instance.cancelled:
        _send_cancel_notices(instance)

    # Cancelled: True -> False
    elif old_cancelled and not instance.cancelled:
        _send_back_on_notices(instance)

    # Changed start time (not cancelled)
    elif (
        not instance.cancelled and old_starts_at is not None and instance.starts_at != old_starts_at
    ):
        allowed, _, _ = check_fixed_window(
            "session_change_notice",
            f"{club.id}:{instance.id}",
            settings.RATELIMIT_SESSION_CHANGE_NOTICE_ATTEMPTS,
            settings.RATELIMIT_SESSION_CHANGE_NOTICE_WINDOW,
        )
        if not allowed:
            instance._mail_change_notice_skipped = True
            return
        _send_change_notices(instance, old_starts_at, instance.starts_at)

    # No notice on non-time changes


def change_notice_skipped(session) -> bool:
    """True if the last save of this session skipped the change email (daily limit)."""
    return getattr(session, "_mail_change_notice_skipped", False)


def _send_cancel_notices(session):
    """Send session_cancelled notices respecting notice opt-out and No answers."""
    from accounts.models import Membership
    from mail.builders_sessions import build_cancelled
    from mail.models import EmailMessage, EmailPreference, NoticeSent
    from mail.reminders import _is_opted_out, _member_said_no
    from mail.service import queue_email

    club = session.club

    # Same eligibility as reminders: every member unless they answered "no"
    memberships = Membership.objects.current().filter(club=club).distinct().select_related("user")

    for membership in memberships:
        # Skip if the member said no
        if _member_said_no(membership, session):
            continue

        # Skip if opted out of notices
        if _is_opted_out(membership, EmailPreference.Kind.NOTICE):
            continue

        user = membership.user

        # Check dedupe for cancel
        cancel_key = f"{session.id}"
        if NoticeSent.objects.filter(
            kind=NoticeSent.Kind.CANCEL, key=cancel_key, user=user
        ).exists():
            continue

        # Check if email is suppressed
        if _is_suppressed(user.email):
            continue

        subject, text, html = build_cancelled(club, session, membership=membership)
        result = queue_email(
            kind=EmailMessage.Kind.CANCEL,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )

        if result.status == "queued" and result.message:
            NoticeSent.objects.create(
                kind=NoticeSent.Kind.CANCEL,
                key=cancel_key,
                user=user,
            )


def _send_back_on_notices(session):
    """Email the people who got the cancel email that the session is back on.

    Deletes the session's cancel records, so a later cancel emails again.
    """
    from accounts.models import Membership
    from mail.builders_sessions import build_back_on
    from mail.models import EmailMessage, EmailPreference, NoticeSent
    from mail.reminders import _is_opted_out, _is_suppressed
    from mail.service import queue_email

    club = session.club
    sent = NoticeSent.objects.filter(kind=NoticeSent.Kind.CANCEL, key=f"{session.id}")
    user_ids = list(sent.values_list("user_id", flat=True))
    memberships = (
        Membership.objects.current()
        .filter(club=club, user_id__in=user_ids)
        .distinct()
        .select_related("user")
    )

    for membership in memberships:
        if _is_opted_out(membership, EmailPreference.Kind.NOTICE):
            continue
        user = membership.user
        if _is_suppressed(user.email):
            continue
        subject, text, html = build_back_on(club, session, membership=membership)
        queue_email(
            kind=EmailMessage.Kind.CHANGE,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )

    sent.delete()


def _send_change_notices(session, old_start, new_start):
    """Send session_changed notices to reminder-eligible members."""
    from accounts.models import Membership
    from mail.builders_sessions import build_changed
    from mail.models import EmailMessage, EmailPreference, NoticeSent
    from mail.reminders import _is_opted_out, _is_suppressed, _member_said_no
    from mail.service import queue_email

    club = session.club

    # Same eligibility as reminders: every member unless they answered "no"
    memberships = Membership.objects.current().filter(club=club).distinct().select_related("user")

    for membership in memberships:
        # Skip if the member said no
        if _member_said_no(membership, session):
            continue

        # Skip if opted out of notices
        if _is_opted_out(membership, EmailPreference.Kind.NOTICE):
            continue

        user = membership.user
        # Dedupe key includes new start time
        change_key = f"{session.id}:{new_start.isoformat()}"

        if NoticeSent.objects.filter(
            kind=NoticeSent.Kind.CHANGE, key=change_key, user=user
        ).exists():
            continue

        if _is_suppressed(user.email):
            continue

        subject, text, html = build_changed(
            club, session, old_start, new_start, membership=membership
        )
        result = queue_email(
            kind=EmailMessage.Kind.CHANGE,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )

        if result.status == "queued" and result.message:
            NoticeSent.objects.create(
                kind=NoticeSent.Kind.CHANGE,
                key=change_key,
                user=user,
            )


def _is_suppressed(email: str) -> bool:
    """Check if an email is suppressed (do-not-email or .invalid)."""
    normalized = email.strip().lower()
    if normalized.endswith(".invalid"):
        return True
    from mail.models import DoNotEmail

    return DoNotEmail.objects.filter(address=normalized).exists()
