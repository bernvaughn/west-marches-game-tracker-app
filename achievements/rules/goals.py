"""Club goal rules: gifts to a club goal."""

from django.db.models import Exists, OuterRef

from goals.models import GoalGift
from ledger.models import LedgerEntry

from . import Rule, count_rule, local_date, register


def _gifts(character):
    reversed_entry = LedgerEntry.objects.filter(reverses=OuterRef("ledger_entry_id"))
    return GoalGift.objects.filter(character=character, goal__club_id=character.club_id).exclude(
        Exists(reversed_entry)
    )


for _count, _title in ((1, "Pitched in"), (5, "Pillar of the town")):
    _earned, _progress = count_rule(
        _gifts, _count, local_date("created"), order_by=("created", "id")
    )
    register(
        Rule(
            key=f"goals_{_count}",
            title=_title,
            description=(
                "Gave to a club goal once" if _count == 1 else f"Gave to a club goal {_count} times"
            ),
            group="goals",
            order=_count,
            earned_on=_earned,
            progress=_progress,
            triggers=(("goals.GoalGift", "character"),),
        )
    )
