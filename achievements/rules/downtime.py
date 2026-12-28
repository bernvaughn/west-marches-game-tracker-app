"""Downtime rules: finished downtime actions."""

from downtime.models import DowntimeResult

from . import Rule, count_rule, local_date, register


def _results(character):
    return DowntimeResult.objects.filter(character=character, action__club_id=character.club_id)


for _count, _title in ((1, "Odd jobs"), (10, "Busy hands")):
    _earned, _progress = count_rule(
        _results, _count, local_date("created"), order_by=("created", "id")
    )
    register(
        Rule(
            key=f"downtime_{_count}",
            title=_title,
            description="Did 1 downtime action"
            if _count == 1
            else f"Did {_count} downtime actions",
            group="downtime",
            order=_count,
            earned_on=_earned,
            progress=_progress,
            triggers=(("downtime.DowntimeResult", "character"),),
        )
    )
