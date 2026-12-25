"""Render a reminder with a link to the post-session newsletter editor."""

from django.conf import settings
from django.urls import reverse

from mail.builders import register_email_extra, render_email
from mail.models import EmailMessage
from mail.preferences import unsubscribe_extra
from play_sessions.models import PlaySession

register_email_extra("newsletter_reminder", unsubscribe_extra("newsletter_reminder"), order=900)


def build_reminder_email(session: PlaySession, membership=None) -> tuple[str, str, str]:
    club = session.club
    editor_path = reverse(
        "newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk}
    )
    return render_email(
        EmailMessage.Kind.NEWSLETTER_REMINDER,
        "newsletter_reminder",
        {
            "session": session,
            "membership": membership,
            "editor_url": f"{settings.SITE_URL.rstrip('/')}{editor_path}",
            "subject": f"{club.name} newsletter reminder: {session.title}",
        },
        club,
    )
