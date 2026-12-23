"""Downtime rules: finished downtime actions."""

from downtime.models import DowntimeResult
from play_sessions.core import to_club_local

from . import Rule, register


def _results(character):
    return DowntimeResult.objects.filter(character=character, action__club_id=character.club_id)


def _earned_on(count):
    def earned_on(character):
        rows = list(_results(character).order_by("created", "id")[count - 1 : count])
        if not rows:
            return None
        return to_club_local(character.club, rows[0].created).date()

    return earned_on


def _progress(count):
    def progress(character):
        return _results(character).count(), count

    return progress


for _count, _title in ((1, "Odd jobs"), (10, "Busy hands")):
    register(
        Rule(
            key=f"downtime_{_count}",
            title=_title,
            description="Did 1 downtime action"
            if _count == 1
            else f"Did {_count} downtime actions",
            group="downtime",
            order=_count,
            earned_on=_earned_on(_count),
            progress=_progress(_count),
            triggers=(("downtime.DowntimeResult", "character"),),
        )
    )
