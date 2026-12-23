"""The "Tables" section on the session page."""

from django.urls import reverse

from . import core, tables
from .models import SessionTable
from .table_access import can_run_table
from .tables_forms import AddTableForm
from .views.tables import can_add_table, can_remove_table


def _named(session):
    return SessionTable.objects.filter(session=session, is_default=False).exists()


def _visible_fn(request, session):
    """Hide the section for a club with one game, except the add form for a GM."""
    return _named(session) or can_add_table(request.user, session)


def _row(user, table):
    can_run = can_run_table(user, table)
    links = []
    if can_run:
        links = [
            {"label": "Take attendance", "url": tables.table_link("attendance", table)},
            {"label": "Wrap up", "url": tables.table_link("wrapup", table)},
            {"label": "Recap", "url": tables.table_link("recap", table)},
        ]
    state = tables.table_state(table)
    remove_url = None
    if can_remove_table(user, table):
        remove_url = reverse(
            "play_sessions:table_remove",
            args=[table.session.club.slug, table.session_id, table.pk],
        )
    return {
        "table": table,
        "label": table.label,
        "gm_name": "Any GM" if table.gm is None else table.gm.display_name or "A GM",
        "characters": list(tables.table_characters(table)),
        "state": state,
        "state_label": tables.STATE_LABELS[state],
        "links": links,
        "remove_url": remove_url,
        "is_mine": table.gm_id is not None and table.gm_id == user.pk,
    }


def _context_fn(request, session):
    named = _named(session)
    can_add = can_add_table(request.user, session)
    rows = []
    if named:
        rows = [_row(request.user, t) for t in tables.tables_for(session)]
    return {
        "tables_section": {
            "named": named,
            "rows": rows,
            "can_add": can_add,
            "add_form": AddTableForm(),
            "add_url": reverse("play_sessions:table_add", args=[request.club.slug, session.pk]),
        }
    }


def register():
    """Register the "Tables" session section."""
    core.register_session_section(
        key="tables",
        order=12,
        template="play_sessions/_tables_section.html",
        context_fn=_context_fn,
        visible_fn=_visible_fn,
    )
