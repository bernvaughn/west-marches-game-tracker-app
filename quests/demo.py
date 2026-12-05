from datetime import timedelta

from django.utils import timezone

from items.models import Item
from ledger import demo as ledger_demo
from ledger.models import LedgerEntry
from ledger.services import Line, record

from .models import Quest, QuestRequirement, QuestReward


def seed(club):
    quest, _ = Quest.objects.get_or_create(
        club=club,
        name="Pelts for the Tanner",
        defaults={
            "description": "The tanner pays well for wolf pelts.",
            "start_date": timezone.localdate() - timedelta(days=7),
        },
    )
    pelt = Item.objects.get(club=club, name="Wolf pelt")
    potion = Item.objects.get(club=club, name="Healing potion")
    QuestRequirement.objects.get_or_create(quest=quest, item=pelt, defaults={"quantity": 3})
    QuestReward.objects.get_or_create(quest=quest, item=None, coins=1000, defaults={"quantity": 0})
    QuestReward.objects.get_or_create(quest=quest, item=potion, defaults={"quantity": 1})

    # Second quest: needs Parchment sheets (stacked item demo)
    cartographer, _ = Quest.objects.get_or_create(
        club=club,
        name="Maps for the Cartographer",
        defaults={
            "description": "The cartographer needs parchment sheets to finish the regional map.",
            "start_date": timezone.localdate() - timedelta(days=3),
        },
    )
    parchment = Item.objects.get(club=club, name="Parchment")
    QuestRequirement.objects.get_or_create(
        quest=cartographer, item=parchment, defaults={"quantity": 10}
    )
    QuestReward.objects.get_or_create(
        quest=cartographer, item=None, coins=500, defaults={"quantity": 0}
    )

    # Third quest: limited completions, shows "N left" on session pack
    torch_quest, _ = Quest.objects.get_or_create(
        club=club,
        name="Torches for the Watch",
        defaults={
            "description": "The town watch needs torches for the night patrols.",
            "start_date": timezone.localdate() - timedelta(days=2),
            "max_completions": 3,
            "max_per_character": 1,
        },
    )
    torch = Item.objects.get(club=club, name="Torch")
    QuestRequirement.objects.get_or_create(
        quest=torch_quest, item=torch, defaults={"quantity": 4}
    )
    QuestReward.objects.get_or_create(
        quest=torch_quest, item=None, coins=300, defaults={"quantity": 0}
    )

    # Fourth quest: ended 5 days ago (ended badge)
    ended_quest, _ = Quest.objects.get_or_create(
        club=club,
        name="Rats in the Cellar",
        defaults={
            "description": "Clear the rats from the tavern cellar.",
            "start_date": timezone.localdate() - timedelta(days=20),
            "end_date": timezone.localdate() - timedelta(days=5),
        },
    )
    QuestReward.objects.get_or_create(
        quest=ended_quest, item=None, coins=200, defaults={"quantity": 0}
    )

    # Fifth quest: starts in 10 days (upcoming badge)
    upcoming_quest, _ = Quest.objects.get_or_create(
        club=club,
        name="Midwinter Lanterns",
        defaults={
            "description": "Light the lanterns for the midwinter festival.",
            "start_date": timezone.localdate() + timedelta(days=10),
        },
    )
    QuestReward.objects.get_or_create(
        quest=upcoming_quest, item=None, coins=500, defaults={"quantity": 0}
    )

    _give_demo_pelts(club, pelt)


def _give_demo_pelts(club, pelt):
    from accounts.models import User
    from player_characters.models import Character

    ledger_demo.seed(club)  # starting coins first; it only runs for empty ledgers
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    note = "Demo: pelts for the tanner"
    if not LedgerEntry.objects.filter(character=aria, note=note).exists():
        gm = User.objects.get(email="gm@example.com")
        record(aria, "award", [Line(pelt, 3)], note=note, actor=gm)
