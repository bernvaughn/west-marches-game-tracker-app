"""Confirm the email of an account made from an invite link. Story U585."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.urls import reverse

from mail import tokens
from mail.builders import register_email_extra, render_email, subject_line
from mail.preferences import unsubscribe_extra, wants
from mail.service import queue_email
from mail.sessions import end_all_sessions

from .models import JoinRequest, Membership, User
from .passwords import save_password_history
from .ratelimit import check_rate_limit, get_rate_limit_key
from .signals import EMAIL_RESET, send_password_set

logger = logging.getLogger(__name__)

PURPOSE = "join_confirm"
TTL = timedelta(hours=24)
register_email_extra("join_request", unsubscribe_extra("join_request"), order=900)

SEND_FAILED = "We could not send the email. Try Send it again later."


def send_failed(result):
    return result.status in ("failed", "refused")


def take_resend_slot(user):
    """Use one slot of the join page resend limit for this user.

    The key equals the one the `join_resend` decorator builds with `_user_key`
    in accounts/views/join.py for a signed-in user, so both share one bucket.
    Returns (allowed, retry_after).
    """
    window = settings.RATELIMIT_JOIN_RESEND_WINDOW
    key = get_rate_limit_key("join_resend", f"user:{user.pk}", window)
    allowed, _remaining, retry_after = check_rate_limit(
        key, settings.RATELIMIT_JOIN_RESEND_ATTEMPTS, window
    )
    return allowed, retry_after


def send_confirm(request, user, link):
    """Issue a fresh 24 hour link, kill older ones and queue the email."""
    tokens.revoke_all(PURPOSE, user)
    raw = tokens.issue(PURPOSE, user, club=link.club, ttl=TTL, extra={"link": link.token})
    context = {
        "subject": subject_line(link.club, "confirm your email"),
        "user": user,
        "club": link.club,
        "auto_approve": link.auto_approve,
        "confirm_url": request.build_absolute_uri(reverse("join_confirm", args=[raw])),
        "detail_rows": [{"label": "Club", "value": link.club.name}],
    }
    subject, text, html = render_email(PURPOSE, PURPOSE, context, link.club)
    return queue_email(
        kind=PURPOSE,
        to=user.email,
        club=link.club,
        user=user,
        subject=subject,
        text=text,
        html=html,
    )


def send_existing_notice(request, user, link):
    """Tell the owner of an address that someone tried to sign up with it.

    Sends at most one a hour for each address. Never raises.
    """
    try:
        key = get_rate_limit_key("join_existing", user.email.lower(), 3600)
        allowed, _remaining, _retry = check_rate_limit(key, 1, 3600)
        if not allowed:
            return None
        context = {
            "subject": subject_line(link.club, "someone tried to sign up with your email"),
            "user": user,
            "club": link.club,
            "sign_in_url": request.build_absolute_uri(reverse("login")),
            "reset_url": request.build_absolute_uri(reverse("mail_public:forgot_password")),
        }
        subject, text, html = render_email("join_existing", "join_existing", context, link.club)
        return queue_email(
            kind="join_existing",
            to=user.email,
            club=link.club,
            user=user,
            subject=subject,
            text=text,
            html=html,
        )
    except Exception:
        logger.exception("Could not queue the join_existing email for user %s", user.pk)
        return None


def confirm(raw, *, new_password=None):
    """Consume the link and confirm the email together with any password reset."""
    with transaction.atomic():
        tok = tokens.consume(raw, PURPOSE)
        if tok is None:
            return None
        if new_password is None:
            User.objects.filter(pk=tok.user_id).update(email_unconfirmed_since=None)
            return tok

        user = tok.user
        user.set_password(new_password)
        user.email_unconfirmed_since = None
        user._mail_skip_password_notice = True
        user.save(update_fields=["password", "email_unconfirmed_since"])
        save_password_history(user, new_password)
        send_password_set(user, EMAIL_RESET)

    end_all_sessions(user)
    return tok


def _next_step(request, jr):
    """Return the session rows, the one button and the club link line for the email."""
    from django.utils import timezone
    from django.utils.formats import date_format

    from accounts.features import feature_enabled
    from play_sessions.core import to_club_local
    from play_sessions.models import PlaySession
    from play_sessions.timefmt import format_session_time

    club = jr.club
    club_url = request.build_absolute_uri(reverse("club_home", args=[club.slug]))
    session = None
    if feature_enabled(club, "sessions"):
        session = (
            PlaySession.objects.for_club(club)
            .filter(cancelled=False, starts_at__gt=timezone.now())
            .order_by("starts_at", "id")
            .first()
        )
    if session is not None:
        when = format_session_time(session.starts_at, club)
        if session.ends_at:
            when = f"{when} - {format_session_time(session.ends_at, club)}"
        day = date_format(to_club_local(club, session.starts_at), "l, j M Y")
        rows = [{"label": "Date", "value": f"{day} at {when}"}]
        if session.location:
            rows.append({"label": "Location", "value": session.location})
        url = request.build_absolute_uri(
            reverse("play_sessions:session_detail", args=[club.slug, session.pk])
        )
        return rows, url, "Say if you are coming", True
    membership = Membership.objects.current().filter(club=club, user=jr.user).first()
    if membership is None or not membership.characters.exists():
        url = request.build_absolute_uri(reverse("characters:guided", args=[club.slug]))
        return [], url, "Make your first character", True
    return [], club_url, "Open the club", False


def email_approved(request, jr):
    """Queue the approval email. Never raises: the approval is already committed."""
    club = jr.club
    try:
        rows, button_url, button_label, show_club_line = _next_step(request, jr)
        subject, text, html = render_email(
            "join_approved",
            "join_approved",
            {
                "subject": f"You joined {club.name}",
                "club": club,
                "by_admin": jr.decided_by_id is not None,
                "club_url": request.build_absolute_uri(reverse("club_home", args=[club.slug])),
                "detail_rows": rows,
                "button_url": button_url,
                "button_label": button_label,
                "show_club_line": show_club_line,
            },
            club,
        )
        return queue_email(
            kind="join_approved",
            to=jr.user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=jr.user,
        )
    except Exception:
        logger.exception("Could not queue the join_approved email for request %s", jr.pk)
        return None


def email_admins(request, jr):
    """Tell each club admin who wants notice emails that a request waits. Never raises."""
    club = jr.club
    try:
        asker = jr.user
        name = asker.display_name or asker.email
        requests_url = request.build_absolute_uri(reverse("invites:requests", args=[club.slug]))
        admins = Membership.objects.current().filter(
            club=club, is_club_admin=True, user__is_active=True
        )
        for membership in admins.select_related("user"):
            admin = membership.user
            if not admin.email or not wants(membership, "notice"):
                continue
            subject = f"{name} asked to join {club.name}"
            context = {
                "subject": subject,
                "club": club,
                "membership": membership,
                "user": admin,
                "asker_name": name,
                "asker_email": asker.email,
                "requests_url": requests_url,
            }
            subject, text, html = render_email("join_request", "join_request", context, club)
            queue_email(
                kind="join_request",
                to=admin.email,
                club=club,
                user=admin,
                subject=subject,
                text=text,
                html=html,
            )
    except Exception:
        logger.exception("Could not queue the join_request emails for request %s", jr.pk)


def email_admins_for_user(request, user):
    """Email the admins of every pending link request this user now has confirmed."""
    waiting = JoinRequest.objects.filter(
        user=user, source=JoinRequest.Source.LINK, status=JoinRequest.Status.PENDING
    ).select_related("user", "club")
    for jr in waiting:
        email_admins(request, jr)
