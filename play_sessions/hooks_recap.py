"""Hooks for the recap feature: registers the session detail section and the
last-session dashboard provider.
"""

from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import BaseDashboardProvider, register_provider
from accounts.permissions import can_see_gm_details

from . import core, haul, last_session, table_access, tables


def _recap_rows(session):
    rows = []
    for table in tables.tables_for(session):
        text = (session.recap or table.recap) if table.is_default else table.recap
        if not text.strip():
            continue
        if table.is_default:
            heading = "Club table"
        elif table.gm_id and table.gm.display_name:
            heading = table.gm.display_name
        else:
            heading = table.label
        rows.append({"heading": heading, "text": text, "is_default": table.is_default})
    return rows


def _guest_table(request, session):
    own = tables.my_table(request.user, session)
    if own is not None and table_access.can_run_table(request.user, own):
        return own
    return None


def _context_fn(request, session):
    club = request.club
    manager = core.can_manage_sessions(request.user, club)
    rows = _recap_rows(session)
    edit_url = reverse(
        "play_sessions:recap_edit", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    edit_label = "Edit recap and notes"
    own = None if manager else _guest_table(request, session)
    if own is not None:
        edit_url = tables.table_link("recap", own)
        edit_label = "Edit recap"
    context = {
        "recap": bool(rows),
        "recap_rows": rows,
        "show_headings": bool(rows) and not (len(rows) == 1 and rows[0]["is_default"]),
        "can_edit_recap": manager or own is not None,
        "recap_edit_url": edit_url,
        "recap_edit_label": edit_label,
    }
    if manager:
        context["gm_notes"] = session.gm_notes
    return context


def _visible_fn(request, session):
    if core.can_manage_sessions(request.user, request.club):
        return True
    return bool(_recap_rows(session)) or _guest_table(request, session) is not None


def _haul_context(request, session):
    return {
        "haul_rows": haul.for_viewer(request.user, request.club, session),
        "haul_all": can_see_gm_details(request.user, request.club),
    }


def _haul_visible(request, session):
    return bool(haul.for_viewer(request.user, request.club, session))


class LastSessionProvider(BaseDashboardProvider):
    """Dashboard provider for the 'Last session' card.

    Key: last_session
    Order: 10 (after quick_actions at 1, before notices at 2)
    """

    key = "last_session"
    order = 10
    template = "play_sessions/_dashboard_last_session.html"

    def get_context(self, request, club, character, membership):
        now = timezone.now()
        context = last_session.build(club, membership, character, now)
        if context is None:
            return {}
        session = last_session.latest_ended_session(club, now)
        return {
            "last_session": context,
            "haul": haul.character_haul(session, character),
            "haul_url": f"{context['session']['detail_url']}#section-haul",
        }

    def should_show(self, request, club, character, membership):
        now = timezone.now()
        return last_session.latest_ended_session(club, now) is not None


def register():
    """Register the recap section for session detail and the last-session provider."""
    core.register_session_section(
        key="recap",
        order=80,
        template="play_sessions/_recap_section.html",
        context_fn=_context_fn,
        visible_fn=_visible_fn,
    )
    core.register_session_section(
        key="haul",
        order=85,
        template="play_sessions/_haul_section.html",
        context_fn=_haul_context,
        visible_fn=_haul_visible,
    )
    register_provider(LastSessionProvider())
