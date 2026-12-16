"""Service notice: tell club members that the calendar link was reset."""

from django.urls import reverse

from accounts.models import Membership
from mail.builders import base_context, render_email
from mail.models import EmailMessage
from mail.service import email_disabled_reason, email_enabled, queue_email
from sandbox.conf import demo_mode


def notice_unavailable_reason() -> str:
    """Why no email can go out now, or an empty string when email works."""
    if demo_mode():
        return "Email is off in the demo."
    if not email_enabled():
        return email_disabled_reason()
    return ""


def notice_recipients(club):
    """Current, active members with an address. Deactivated and removed members are out."""
    return (
        Membership.objects.current()
        .filter(club=club, user__is_active=True)
        .exclude(user__email="")
        .select_related("user")
    )


def send_calendar_reset_notices(club) -> int:
    """Queue one notice per member. Return how many were queued.

    The notice is a service message: it ignores reminder and newsletter choices.
    It never holds the new link or token.
    """
    subject = f"{club.name}: the calendar link changed"
    calendar_path = reverse("play_sessions:calendar", args=[club.slug])
    site_url = base_context(club, "calendar_reset")["site_url"]
    context = {
        "subject": subject,
        "club": club,
        "calendar_path": calendar_path,
        "calendar_url": f"{site_url}{calendar_path}",
    }
    _, text, html = render_email("calendar_reset", "calendar_link_reset", context, club)
    queued = 0
    for membership in notice_recipients(club):
        result = queue_email(
            kind=EmailMessage.Kind.CALENDAR_RESET,
            to=membership.user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=membership.user,
        )
        if result.status == "queued":
            queued += 1
    return queued
