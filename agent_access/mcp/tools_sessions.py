"""Agent tools: read the club's play sessions (story A94).

Read only. GM notes, RSVPs, attendance confirmers and emails are never returned.
"""

from typing import Any

from django.db.models import Count, Q
from django.utils import timezone

from play_sessions.models import PlaySession, SessionAttendance, SessionAward, TableUpdate
from play_sessions.tables import table_characters, table_state, tables_for

from .paging import paginate
from .server import ToolError, agent_tool


def _iso(value):
    return value.isoformat() if value else None


@agent_tool(read_only=True, feature="sessions")
def list_sessions(
    ctx, search: str = "", status: str = "all", limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """List the play sessions of this club.

    `search` is a case-insensitive match on the title; an empty search
    returns every session. `status` is "upcoming" (starts now or later,
    soonest first), "past" (started before now, newest first) or "all"
    (newest first; default). `limit` is clamped to 1..100 (default 25).
    `offset` defaults to 0. Repeat with `offset += limit` until `has_more`
    is false. The result has `sessions`, `total`, `has_more`, `offset` and
    `limit`. Only this club's sessions are returned. Each row has `id`,
    `title`, `starts_at`, `ends_at` (ISO strings or null), `location`,
    `cancelled`, `cancel_reason` (empty if none) and `played_count`
    (characters who played). GM notes are
    never returned. Use `get_session` for who played and the awards.
    """
    status = (status or "all").strip().lower()
    if status not in ("upcoming", "past", "all"):
        raise ToolError(f"Unknown status '{status}'. Use 'upcoming', 'past', or 'all'.")
    qs = PlaySession.objects.for_club(ctx.club).annotate(
        played_count=Count("attendance", filter=Q(attendance__played=True))
    )
    search = (search or "").strip()
    if search:
        qs = qs.filter(title__icontains=search)
    now = timezone.now()
    if status == "upcoming":
        qs = qs.filter(starts_at__gte=now).order_by("starts_at", "pk")
    else:
        if status == "past":
            qs = qs.filter(starts_at__lt=now)
        qs = qs.order_by("-starts_at", "-pk")
    rows, meta = paginate(qs, limit, offset)
    return {
        "sessions": [
            {
                "id": s.pk,
                "title": s.title,
                "starts_at": _iso(s.starts_at),
                "ends_at": _iso(s.ends_at),
                "location": s.location,
                "cancelled": s.cancelled,
                "cancel_reason": s.cancel_reason,
                "played_count": s.played_count,
            }
            for s in rows
        ],
        **meta,
    }


@agent_tool(read_only=True, feature="sessions")
def get_session(ctx, session_id: int) -> dict[str, Any]:
    """Read one play session of this club, with who played and the awards.

    Returns `id`, `title`, `starts_at`, `ends_at`, `location`, `notes`,
    `recap`, `cancelled`, `cancel_reason`, `attendance` (rows of `character_id`,
    `character_name`, `played`) and `awards` (rows of `character_id`,
    `character_name`, `points`), both ordered by character name. An unknown
    id, or the id of another club's session, is an error. GM notes, RSVPs
    and emails are never returned. `tables` has one row per table, club table
    first: `id`, `name`, `gm_name`, `is_default`, `state` (draft, waiting or done),
    `recap`, `characters` (rows of `character_id`, `character_name`) and
    `pending_update_id`. Use `get_character` for a character, `propose_awards` to
    propose awards and `propose_session_update` to propose a table's whole update.
    """
    session = PlaySession.objects.for_club(ctx.club).filter(pk=session_id).first()
    if session is None:
        raise ToolError(f"No session with id {session_id} in this club.")
    attendance = SessionAttendance.objects.filter(session=session).select_related("character")
    awards = SessionAward.objects.filter(session=session).select_related("character")
    pending = dict(
        TableUpdate.objects.filter(
            table__session=session, status=TableUpdate.Status.PENDING
        ).values_list("table_id", "pk")
    )
    tables = []
    for table in tables_for(session):
        recap = (session.recap or table.recap) if table.is_default else table.recap
        tables.append(
            {
                "id": table.pk,
                "name": table.label,
                "gm_name": table.gm.display_name if table.gm_id else "",
                "is_default": table.is_default,
                "state": table_state(table),
                "recap": recap,
                "characters": [
                    {"character_id": c.pk, "character_name": c.name}
                    for c in table_characters(table)
                ],
                "pending_update_id": pending.get(table.pk),
            }
        )
    return {
        "id": session.pk,
        "title": session.title,
        "starts_at": _iso(session.starts_at),
        "ends_at": _iso(session.ends_at),
        "location": session.location,
        "notes": session.notes,
        "recap": session.recap,
        "cancelled": session.cancelled,
        "cancel_reason": session.cancel_reason,
        "attendance": [
            {"character_id": a.character_id, "character_name": a.character.name, "played": a.played}
            for a in sorted(attendance, key=lambda a: (a.character.name, a.pk))
        ],
        "awards": [
            {"character_id": a.character_id, "character_name": a.character.name, "points": a.points}
            for a in sorted(awards, key=lambda a: (a.character.name, a.pk))
        ],
        "tables": tables,
    }
