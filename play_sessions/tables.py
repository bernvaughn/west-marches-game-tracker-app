"""Read helpers for session tables."""

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse

from player_characters.models import Character

from .models import SessionAttendance, SessionTable, SessionWrapup, TableUpdate

DRAFT = "draft"
WAITING = "waiting"
DONE = "done"
STATE_LABELS = {DRAFT: "Draft", WAITING: "Waiting for a GM", DONE: "Done"}

_LINKS = {
    "attendance": "play_sessions:attendance",
    "wrapup": "play_sessions:wrapup",
    "recap": "play_sessions:recap_edit",
}


def default_table(session):
    """Return the session's club table, creating it on first use."""
    try:
        with transaction.atomic():
            table, _ = SessionTable.objects.get_or_create(session=session, is_default=True)
    except IntegrityError:
        table = SessionTable.objects.get(session=session, is_default=True)
    return table


def tables_for(session):
    """Return the session's tables, the club table first."""
    default_table(session)
    return SessionTable.objects.filter(session=session).select_related("gm")


def my_table(user, session):
    if not user.is_authenticated:
        return None
    return SessionTable.objects.filter(session=session, gm=user).first()


def seat_of(character, session):
    """Return the table where the character played, or None."""
    row = (
        SessionAttendance.objects.filter(session=session, character=character, played=True)
        .select_related("table")
        .first()
    )
    if row is None:
        return None
    return row.table or default_table(session)


def table_wrapup(table):
    """Return the table's active wrap-up. The club table also owns an untabled one."""
    wrapups = SessionWrapup.objects.filter(undone_at__isnull=True)
    if table.is_default:
        wrapups = wrapups.filter(session_id=table.session_id)
        return wrapups.filter(Q(table=table) | Q(table__isnull=True)).first()
    return wrapups.filter(table=table).first()


def table_state(table):
    if table_wrapup(table) is not None:
        return DONE
    if TableUpdate.objects.filter(table=table, status=TableUpdate.Status.PENDING).exists():
        return WAITING
    return DRAFT


def pending_update(table):
    """Return the table's pending update, or None."""
    return TableUpdate.objects.filter(table=table, status=TableUpdate.Status.PENDING).first()


def table_characters(table):
    """Return the characters who played at the table, by name."""
    seats = SessionAttendance.objects.filter(session_id=table.session_id, played=True)
    if table.is_default:
        seats = seats.filter(Q(table=table) | Q(table__isnull=True))
    else:
        seats = seats.filter(table=table)
    return Character.objects.filter(pk__in=seats.values("character_id")).order_by("name")


def is_idle_default(table, tables):
    """True when the default table has no seats and other tables exist.

    ``tables`` is the list from :func:`tables_for` (default table first),
    passed in once so this stays cheap. Old untabled seats still count as
    seats, so the row stays visible while they exist.
    """
    if not table.is_default:
        return False
    if len(tables) <= 1:
        return False
    return not table_characters(table)


def counted_tables(session):
    """Return the tables the session page lists: all tables but an idle club table."""
    all_tables = list(tables_for(session))
    return [t for t in all_tables if not is_idle_default(t, all_tables)]


def all_wrapped_up(session):
    """True when every counted table has an active wrap-up."""
    return all(table_wrapup(t) is not None for t in counted_tables(session))


def unfinished_session_ids(session_ids):
    """Return the ids of sessions with a counted table that has no active wrap-up.

    Mirrors :func:`all_wrapped_up` for many sessions in three queries. It creates
    no rows: a session with no table row acts as one club table.
    """
    session_ids = list(session_ids)
    tables = {}
    for pk, sid, is_default in SessionTable.objects.filter(session_id__in=session_ids).values_list(
        "pk", "session_id", "is_default"
    ):
        tables.setdefault(sid, []).append((pk, is_default))
    wrapped = set()
    for sid, tid in SessionWrapup.objects.filter(
        session_id__in=session_ids, undone_at__isnull=True
    ).values_list("session_id", "table_id"):
        wrapped.add((sid, tid))
    seated = set(
        SessionAttendance.objects.filter(session_id__in=session_ids, played=True)
        .values_list("session_id", "table_id")
        .distinct()
    )
    unfinished = set()
    for sid in session_ids:
        rows = tables.get(sid, [])
        club = next((pk for pk, is_default in rows if is_default), None)
        others = [pk for pk, is_default in rows if not is_default]
        club_done = (sid, club) in wrapped or (sid, None) in wrapped
        club_seats = (sid, club) in seated or (sid, None) in seated
        if (not others or club_seats) and not club_done:
            unfinished.add(sid)
        elif any((sid, pk) not in wrapped for pk in others):
            unfinished.add(sid)
    return unfinished


def shown_tables(user, session):
    """Return the tables to list: own table, then others by creation, then the club table.

    An idle club table (no seats, another table exists) is left out for everyone.
    """
    uid = user.pk if user.is_authenticated else None

    def rank(table):
        if uid is not None and table.gm_id == uid:
            return 0
        return 2 if table.is_default else 1

    return sorted(counted_tables(session), key=rank)


def gm_line(table):
    """Return the GM line for a club table without a GM, else None."""
    if table.is_default and table.gm_id is None:
        return "Any GM can run it"
    return None


def table_link(name, table):
    url = reverse(_LINKS[name], args=[table.session.club.slug, table.session_id])
    return f"{url}?table={table.pk}"


def table_recaps(session):
    """Return each table's non-empty recap with its GM's name, club table first.

    The club table's text is the session recap, which the older forms still write.
    GM notes are never read.
    """
    recaps = []
    for table in tables_for(session):
        text = table.recap
        if table.is_default:
            text = session.recap or text
        text = (text or "").strip()
        if not text:
            continue
        recaps.append(
            {
                "table_id": table.pk,
                "is_default": table.is_default,
                "label": table.label,
                "gm_name": table.gm.display_name if table.gm_id else "",
                "text": text,
            }
        )
    return recaps


def sent_back_update(table, user):
    """Return the table's newest update when a GM sent it back to this user, else None."""
    newest = TableUpdate.objects.filter(table=table).select_related("decided_by").first()
    if (
        newest is not None
        and newest.status == TableUpdate.Status.RETURNED
        and newest.proposed_by_id == user.pk
    ):
        return newest
    return None
