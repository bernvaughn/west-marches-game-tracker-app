"""The welcome email for the admin of a new club."""

from django.urls import reverse

from accounts.first_steps import STEPS
from mail.builders import render_email
from mail.service import queue_email
from mail.tokens import issue


def queue_club_welcome(request, user, club, set_up_by, *, with_link):
    """Queue the welcome email. With a link, it holds a 7-day sign-in link."""
    welcome_link = None
    if with_link:
        raw = issue("welcome", user, club=club)
        welcome_link = request.build_absolute_uri(
            reverse("mail_public:welcome_set_password", args=[raw])
        )
    subject, text, html = render_email(
        "welcome",
        "club_welcome",
        {
            "subject": f"Welcome to {club.name}",
            "club": club,
            "user": user,
            "set_up_by": set_up_by.display_name or set_up_by.email,
            "welcome_link": welcome_link,
            "steps": [label for _key, label, _url in STEPS],
        },
        club,
    )
    return queue_email(
        kind="welcome",
        to=user.email,
        club=club,
        subject=subject,
        text=text,
        html=html,
        user=user,
    )
