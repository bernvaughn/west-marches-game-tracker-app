"""Hook for the "Improved Initiative" session section."""

from django.urls import reverse

from . import core


def _visible(request, session):
    return not session.cancelled and core.can_manage_sessions(request.user, request.club)


def _context(request, session):
    url = reverse(
        "play_sessions:initiative_picker",
        kwargs={"club_slug": request.club.slug, "pk": session.pk},
    )
    return {"initiative_url": url}


def register():
    core.register_session_section(
        "initiative", 30, "play_sessions/_initiative_section.html", _context, visible_fn=_visible
    )
