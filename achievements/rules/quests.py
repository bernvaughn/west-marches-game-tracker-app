"""Quest rules: completed quests."""

from quests.models import QuestCompletion

from . import Rule, count_rule, register


def _completions(character):
    return QuestCompletion.objects.filter(character=character, quest__club_id=character.club_id)


for _count, _title in ((1, "First quest"), (10, "Seasoned adventurer")):
    _earned, _progress = count_rule(
        _completions, _count, lambda character, row: row.date, order_by=("date", "id")
    )
    register(
        Rule(
            key=f"quests_{_count}",
            title=_title,
            description="Completed 1 quest" if _count == 1 else f"Completed {_count} quests",
            group="quests",
            order=_count,
            earned_on=_earned,
            progress=_progress,
            triggers=(("quests.QuestCompletion", "character"),),
        )
    )
