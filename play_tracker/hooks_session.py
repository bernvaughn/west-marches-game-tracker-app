"""The "Table sheets" section on the play session page."""

from django.urls import reverse

from play_sessions import core


def _visible(request, session):
    return not session.cancelled and core.can_manage_sessions(request.user, request.club)


def _context(request, session):
    url = reverse("play_tracker:table_sheets", args=[request.club.slug])
    roster_url = reverse("play_tracker:roster", args=[request.club.slug, session.pk])
    return {"table_sheets_url": f"{url}?session={session.pk}", "roster_url": roster_url}


def register():
    core.register_session_section(
        "table_sheets", 35, "play_tracker/_session_table_sheets.html", _context, visible_fn=_visible
    )
