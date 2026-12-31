"""The "Tables" section on the session page."""

from django.urls import reverse

from accounts.names import person_name
from accounts.permissions import is_game_master

from . import core, session_guests, tables
from .models import SessionTable
from .table_access import can_finalize_table, can_run_table, state_label
from .tables_forms import AddTableForm, GuestForm
from .views.tables import can_add_table, can_change_guest, can_remove_table


def _named(session):
    return SessionTable.objects.filter(session=session, is_default=False).exists()


def _visible_fn(request, session):
    """Hide the section for a club with one game, except the add form for a GM."""
    return (
        _named(session)
        or can_add_table(request.user, session)
        or session_guests.can_name(request.user, session)
    )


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
    if state == tables.WAITING:
        update = tables.pending_update(table)
        if update is not None and can_finalize_table(user, table):
            review = reverse(
                "play_sessions:table_update",
                args=[table.session.club.slug, table.session_id, update.pk],
            )
            links.insert(0, {"label": "Review update", "url": review})
    remove_url = None
    if can_remove_table(user, table):
        remove_url = reverse(
            "play_sessions:table_remove",
            args=[table.session.club.slug, table.session_id, table.pk],
        )
    guest_form = guest_url = None
    if can_change_guest(user, table):
        guest_form = GuestForm(
            session=table.session, current=table.gm if table.gm_is_guest else None
        )
        guest_url = reverse(
            "play_sessions:table_guest",
            args=[table.session.club.slug, table.session_id, table.pk],
        )
    gm_name = "Any GM" if table.gm is None else person_name(table.gm)
    if table.gm_is_guest:
        gm_name += " (guest GM)"
    return {
        "guest_form": guest_form,
        "guest_url": guest_url,
        "table": table,
        "label": table.label,
        "gm_name": gm_name,
        "gm_line": tables.gm_line(table),
        "characters": list(tables.table_characters(table)),
        "state": state,
        "show_state": can_run or is_game_master(user, table.session.club),
        "state_label": state_label(user, table, state),
        "links": links,
        "remove_url": remove_url,
        "is_mine": table.gm_id is not None and table.gm_id == user.pk,
    }


def _context_fn(request, session):
    named = _named(session)
    can_add = can_add_table(request.user, session)
    rows = []
    if named:
        rows = [_row(request.user, t) for t in tables.shown_tables(request.user, session)]
    seating_url = None
    if named and not session.cancelled and core.can_manage_sessions(request.user, request.club):
        seating_url = reverse("play_sessions:seating", args=[request.club.slug, session.pk])
    guest_ctx = None
    if session_guests.can_name(request.user, session):
        slug = request.club.slug
        guest_ctx = {
            "rows": [
                {
                    "name": person_name(g.membership.user),
                    "remove_url": reverse(
                        "play_sessions:session_guest_remove", args=[slug, session.pk, g.pk]
                    ),
                }
                for g in session_guests.guests(session)
            ],
            "form": session_guests.GuestPickForm(session=session),
            "add_url": reverse("play_sessions:session_guest_add", args=[slug, session.pk]),
        }
    return {
        "tables_section": {
            "session_guests": guest_ctx,
            "named": named,
            "seating_url": seating_url,
            "rows": rows,
            "can_add": can_add,
            "add_form": AddTableForm(session=session, user=request.user),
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
