"""Data for "The story so far": session recaps, finished goals and the fallen, oldest first."""

from django.db.models import Exists, OuterRef, Q

from accounts.features import feature_enabled

from . import core
from .models import PlaySession, SessionTable


def story_sessions(club):
    """Sessions that have a recap or a table recap, oldest first. Cancelled ones are left out."""
    has_table_recap = SessionTable.objects.filter(session=OuterRef("pk")).exclude(recap="")
    return (
        PlaySession.objects.for_club(club)
        .filter(cancelled=False)
        .filter(~Q(recap="") | Exists(has_table_recap))
        .order_by("starts_at", "id")
    )


def recap_entries(sessions):
    """Map session id to its recap entries, club table first. One query for all the tables."""
    tables = (
        SessionTable.objects.filter(session__in=sessions)
        .select_related("gm")
        .order_by("session_id", "-is_default", "created", "pk")
    )
    by_session = {}
    for table in tables:
        by_session.setdefault(table.session_id, []).append(table)
    result = {}
    for session in sessions:
        entries = []
        tabled = by_session.get(session.pk, [])
        for table in tabled:
            text = table.recap
            if table.is_default:
                text = session.recap or text
            text = (text or "").strip()
            if text:
                entries.append(
                    {
                        "label": table.label,
                        "gm_name": table.gm.display_name if table.gm_id else "",
                        "is_default": table.is_default,
                        "text": text,
                    }
                )
        if not any(t.is_default for t in tabled) and (session.recap or "").strip():
            entries.insert(
                0,
                {
                    "label": "",
                    "gm_name": "",
                    "is_default": True,
                    "text": session.recap.strip(),
                },
            )
        result[session.pk] = entries
    return result


def session_day(club, session):
    return core.to_club_local(club, session.starts_at).date()


def events_between(club, after, until):
    """Finished goals and fallen characters dated after `after`, up to `until` (None = open)."""
    from goals.models import ClubGoal
    from player_characters.models import Character

    def inside(day):
        return (after is None or day > after) and (until is None or day <= until)

    events = []
    if feature_enabled(club, "goals"):
        goals = ClubGoal.objects.for_club(club).filter(finished_at__isnull=False)
        for goal in goals.order_by("finished_at", "id"):
            day = core.to_club_local(club, goal.finished_at).date()
            if inside(day):
                events.append({"kind": "goal", "date": day, "goal": goal})
    if feature_enabled(club, "graveyard"):
        fallen = Character.objects.for_club(club).filter(died_on__isnull=False)
        for character in fallen.order_by("died_on", "id"):
            if inside(character.died_on):
                events.append({"kind": "fallen", "date": character.died_on, "character": character})
    return events
