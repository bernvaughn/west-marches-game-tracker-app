"""Confirm the email of an account made from an invite link. Story U585."""

import logging
from datetime import timedelta

from django.conf import settings
from django.urls import reverse

from mail import tokens
from mail.builders import render_email, subject_line
from mail.service import queue_email

from .models import User
from .ratelimit import check_rate_limit, get_rate_limit_key

logger = logging.getLogger(__name__)

PURPOSE = "join_confirm"
TTL = timedelta(hours=24)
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
            "subject": "Someone tried to sign up with your email",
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


def confirm(raw):
    """Use the link once. Clear the unconfirmed flag. Returns the token or None."""
    tok = tokens.consume(raw, PURPOSE)
    if tok is not None:
        User.objects.filter(pk=tok.user_id).update(email_unconfirmed_since=None)
    return tok


def email_approved(request, jr):
    """Queue the approval email. Never raises: the approval is already committed."""
    club = jr.club
    try:
        subject, text, html = render_email(
            "join_approved",
            "join_approved",
            {
                "subject": f"You joined {club.name}",
                "club": club,
                "by_admin": jr.decided_by_id is not None,
                "club_url": request.build_absolute_uri(reverse("club_home", args=[club.slug])),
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
