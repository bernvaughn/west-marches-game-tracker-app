"""Club goal rules: gifts to a club goal."""

from django.db.models import Exists, OuterRef

from goals.models import GoalGift
from ledger.models import LedgerEntry
from play_sessions.core import to_club_local

from . import Rule, register


def _gifts(character):
    reversed_entry = LedgerEntry.objects.filter(reverses=OuterRef("ledger_entry_id"))
    return GoalGift.objects.filter(character=character, goal__club_id=character.club_id).exclude(
        Exists(reversed_entry)
    )


def _earned_on(count):
    def earned_on(character):
        rows = list(_gifts(character).order_by("created", "id")[count - 1 : count])
        if not rows:
            return None
        return to_club_local(character.club, rows[0].created).date()

    return earned_on


def _progress(count):
    def progress(character):
        return _gifts(character).count(), count

    return progress


for _count, _title in ((1, "Pitched in"), (5, "Pillar of the town")):
    register(
        Rule(
            key=f"goals_{_count}",
            title=_title,
            description=(
                "Gave to a club goal once" if _count == 1 else f"Gave to a club goal {_count} times"
            ),
            group="goals",
            order=_count,
            earned_on=_earned_on(_count),
            progress=_progress(_count),
            triggers=(("goals.GoalGift", "character"),),
        )
    )
