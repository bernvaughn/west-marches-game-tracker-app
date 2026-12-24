"""Starter content for a new club."""

from django.db import transaction

from items.models import Item

from .models import ClubGoal, GoalItemNeed

NAME = "A notice board for the town square"
DESCRIPTION = "The town square needs a notice board, so everyone can see what work is going."
COINS_NEEDED = 500
# (item name, quantity, value in cp of one). The value is the coin fallback.
NEEDS = (("Spikes, Iron", 1, 100), ("Paper (one sheet)", 5, 20))


def seed_notice_board_goal(club):
    """Create the starter goal. A missing item becomes coins of the same value."""
    with transaction.atomic():
        coins = COINS_NEEDED
        needs = []
        for name, quantity, value_cp in NEEDS:
            item = Item.objects.filter(club=club, name=name).order_by("pk").first()
            if item is None:
                coins += value_cp * quantity
            else:
                needs.append((item, quantity))
        goal = ClubGoal.objects.create(
            club=club,
            name=NAME,
            description=DESCRIPTION,
            coins_needed=coins,
            created_by=None,
            is_starter=True,
        )
        for item, quantity in needs:
            GoalItemNeed.objects.create(goal=goal, item=item, quantity=quantity)
    return goal
