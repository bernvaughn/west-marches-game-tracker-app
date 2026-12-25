"""Builder for the what's-new email."""

from django.urls import reverse
from django.utils.formats import date_format

from mail.builders import base_context, register_email_extra, render_email
from mail.preferences import unsubscribe_extra

MAX_LINES = 5

KIND_LABELS = {"shop": "shop", "quest": "quest", "downtime": "downtime action"}

register_email_extra("digest", unsubscribe_extra("digest"), order=900)


def _line(entry, *, new: bool) -> str:
    label = KIND_LABELS.get(entry.kind, entry.kind)
    if new:
        line = f"New {label}: {entry.name}"
    else:
        line = f"{label.capitalize()}: {entry.name}"
    if entry.ends is not None:
        line += f", ends {date_format(entry.ends, 'DATE_FORMAT')}"
    return line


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
        "new": [_line(e, new=True) for e in new[:MAX_LINES]],
        "new_more": max(len(new) - MAX_LINES, 0),
        "ending": [_line(e, new=False) for e in ending[:MAX_LINES]],
        "ending_more": max(len(ending) - MAX_LINES, 0),
        "town_url": town_url,
    }
    return render_email("digest", "whats_new", context, club)
