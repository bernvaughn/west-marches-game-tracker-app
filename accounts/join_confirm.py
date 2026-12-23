"""Confirm the email of an account made from an invite link. Story U585."""

import logging
from datetime import timedelta

from django.urls import reverse

from mail import tokens
from mail.builders import render_email
from mail.service import queue_email

from .models import User

logger = logging.getLogger(__name__)

PURPOSE = "join_confirm"
TTL = timedelta(hours=24)
SEND_FAILED = "We could not send the email. Try Send it again later."


def send_failed(result):
    return result.status in ("failed", "refused")


def send_confirm(request, user, link):
    """Issue a fresh 24 hour link, kill older ones and queue the email."""
    tokens.revoke_all(PURPOSE, user)
    raw = tokens.issue(PURPOSE, user, club=link.club, ttl=TTL, extra={"link": link.token})
    context = {
        "subject": "Confirm your email",
        "user": user,
        "club": link.club,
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
