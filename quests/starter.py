"""Starter content for a new club."""

from items.models import Item

from .models import Quest, QuestRequirement, QuestReward


def seed_torches_quest(club):
    torch = Item.objects.filter(club=club, name="Torch").first()
    if torch is None:
        return None
    quest = Quest.objects.create(
        club=club,
        name="Torches for the Watch",
        description=(
            "The night watch is running low on torches. Bring them a bundle from the "
            "General Store and the sergeant will see you paid."
        ),
        max_per_character=1,
        is_starter=True,
    )
    QuestRequirement.objects.create(quest=quest, item=torch, quantity=5)
    QuestReward.objects.create(quest=quest, item=None, quantity=0, coins=500)
    return quest
