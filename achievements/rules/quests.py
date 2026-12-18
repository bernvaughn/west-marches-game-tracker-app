"""Quest rules: completed quests."""

from quests.models import QuestCompletion

from . import Rule, register


def _earned_on(count):
    def earned_on(character):
        rows = list(
            QuestCompletion.objects.filter(character=character, quest__club_id=character.club_id)
            .order_by("date", "id")
            .values_list("date", flat=True)[count - 1 : count]
        )
        return rows[0] if rows else None

    return earned_on


def _progress(count):
    def progress(character):
        have = QuestCompletion.objects.filter(
            character=character, quest__club_id=character.club_id
        ).count()
        return have, count

    return progress


for _count, _title in ((1, "First quest"), (10, "Seasoned adventurer")):
    register(
        Rule(
            key=f"quests_{_count}",
            title=_title,
            description="Completed 1 quest" if _count == 1 else f"Completed {_count} quests",
            group="quests",
            order=_count,
            earned_on=_earned_on(_count),
            progress=_progress(_count),
            triggers=(("quests.QuestCompletion", "character"),),
        )
    )
