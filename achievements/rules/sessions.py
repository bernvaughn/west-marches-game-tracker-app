"""Attendance rules. Labels come from the Last session card."""

from django.utils import timezone

from play_sessions.core import to_club_local
from play_sessions.last_session import MILESTONES, played_sessions

from . import Rule, register


def _earned_on(count):
    def earned_on(character):
        rows = list(played_sessions(character, timezone.now())[count - 1 : count])
        if not rows:
            return None
        return to_club_local(character.club, rows[0].session.starts_at).date()

    return earned_on


def _progress(count):
    def progress(character):
        return played_sessions(character, timezone.now()).count(), count

    return progress


for _count, _label in MILESTONES:
    register(
        Rule(
            key=f"sessions_{_count}",
            title=_label,
            description="Played 1 session" if _count == 1 else f"Played {_count} sessions",
            group="sessions",
            order=_count,
            earned_on=_earned_on(_count),
            progress=_progress(_count),
            triggers=(("play_sessions.SessionAttendance", "character"),),
        )
    )
