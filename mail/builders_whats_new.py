"""Builder for the what's-new email."""

from django.urls import reverse

from mail.builders import base_context, register_email_extra, render_email
from mail.preferences import unsubscribe_extra

MAX_LINES = 5

register_email_extra("digest", unsubscribe_extra("digest"), order=900)


def build_whats_new(club, membership, found) -> tuple[str, str, str]:
    """Build (subject, text, html) from the `collect` result."""
    new, ending = found["new"], found["ending"]
    town_url = base_context(club, "digest")["site_url"] + reverse(
        "shops:index", kwargs={"club_slug": club.slug}
    )
    context = {
        "club": club,
        "membership": membership,
        "user": membership.user,
        "subject": f"What's new in {club.name}",
        "new": new[:MAX_LINES],
        "new_more": max(len(new) - MAX_LINES, 0),
        "ending": ending[:MAX_LINES],
        "ending_more": max(len(ending) - MAX_LINES, 0),
        "town_url": town_url,
    }
    return render_email("digest", "whats_new", context, club)
