"""Frozen document helpers for newsletter issues (schema v1).

The document is a generic "sections" shape rendered by every reader surface
(page, preview, print, archive, email). Nothing GM-only or hidden is ever
copied into it.
"""

from django.utils import timezone

from .core import to_club_local
from .models import NewsletterIssue

SCHEMA_VERSION = 1


def empty_document(issue, kind):
    """Return the v1 empty document for an issue of the given kind.

    The session block uses club-local times as ISO strings plus display
    strings. recap is empty and sections is empty until content is added.
    """
    session = issue.session
    club = session.club
    starts_at = to_club_local(club, session.starts_at)
    return {
        "version": SCHEMA_VERSION,
        "kind": kind,
        "session": {
            "id": session.pk,
            "title": session.title,
            "starts_at": starts_at.isoformat(),
            "location": session.location,
            "notes": session.notes,
        },
        "recap": "",
        "sections": [],
    }


def section(key, heading, items):
    """Return a document section dict."""
    return {"key": key, "heading": heading, "items": items}


def item(key, title, detail=""):
    """Return a document item dict."""
    return {"key": key, "title": title, "detail": detail}


def apply_selection(doc, selection):
    """Apply a selection to a document: drop keys, add a "From the game master" section.

    Items whose key is in selection["dropped"] are removed from every section.
    Each entry in selection["custom"] becomes an item with key "custom:<id>"
    in a new "From the game master" section appended at the end.
    """
    dropped = set(selection.get("dropped", []))
    for sec in doc["sections"]:
        sec["items"] = [it for it in sec["items"] if it["key"] not in dropped]

    custom = selection.get("custom", [])
    if custom:
        gm_items = [
            item(f"custom:{entry.get('id', '')}", entry.get("text", "")) for entry in custom
        ]
        doc["sections"].append(section("gm", "From the game master", gm_items))
    return doc


def build_live(issue):
    """Build the live (not frozen) document for an issue."""
    from .post_content import build as post_build
    from .pre_content import build as pre_build

    if issue.kind == NewsletterIssue.Kind.POST:
        return post_build(issue)
    return pre_build(issue)


def freeze(issue, by):
    """Freeze the live document into the issue and mark it published.

    published_at is set only on first publish; a correction keeps it.
    """
    issue.frozen = build_live(issue)
    issue.status = NewsletterIssue.Status.PUBLISHED
    issue.published_by = by
    if issue.published_at is None:
        issue.published_at = timezone.now()
    issue.save()
    return issue


def display_document(issue):
    """Return the document to display: frozen if published, otherwise live."""
    if issue.status == NewsletterIssue.Status.PUBLISHED and issue.frozen is not None:
        return issue.frozen
    return build_live(issue)
