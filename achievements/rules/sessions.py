"""Attendance rules. Labels come from the Last session card."""

from django.utils import timezone

from play_sessions.last_session import MILESTONES, played_sessions

from . import Rule, count_rule, local_date, register


def _played(character):
    return played_sessions(character, timezone.now())


for _count, _label in MILESTONES:
    _earned, _progress = count_rule(_played, _count, local_date("session.starts_at"))
    register(
        Rule(
            key=f"sessions_{_count}",
            title=_label,
            description="Played 1 session" if _count == 1 else f"Played {_count} sessions",
            group="sessions",
            order=_count,
            earned_on=_earned,
            progress=_progress,
            triggers=(("play_sessions.SessionAttendance", "character"),),
        )
    )
