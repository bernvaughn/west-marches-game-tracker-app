"""Demo data for goals: one open goal part way done and one finished goal with a reward."""

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from downtime.models import DowntimeAction, DowntimeEntry
from items.models import Item
from player_characters.models import Character

from .giving import give
from .models import ClubGoal, GoalItemNeed
from .rewards import open_rewards, plan_new_action, waiting_rewards


def _gift(goal, character, **kwargs):
    give(goal, character, by=character.owner.user, **kwargs)


def seed(club):
    gm = User.objects.get(email="gm@example.com")
    aria = Character.objects.select_related("owner__user").filter(club=club, name="Aria Windrunner")
    borin = Character.objects.select_related("owner__user").filter(
        club=club, name="Borin Stonefist"
    )
    aria, borin = aria.first(), borin.first()
    pelt = Item.objects.filter(club=club, name="Wolf pelt").first()
    if not (aria and borin and pelt):
        return

    open_goal, created = ClubGoal.objects.get_or_create(
        club=club,
        name="Stock the watch-house for winter",
        defaults={
            "description": "The watch needs coin and wolf pelts before the first snow.",
            "building": "building_site",
            "coins_needed": 4000,
            "created_by": gm,
        },
    )
    if created:
        GoalItemNeed.objects.create(goal=open_goal, item=pelt, quantity=4)
    if not open_goal.gifts.exists():
        _gift(open_goal, aria, coins=1000, items={pelt: 2})
        _gift(open_goal, borin, coins=500)

    if not open_goal.rewards.exists():
        with transaction.atomic():
            action, _ = DowntimeAction.objects.get_or_create(
                club=club,
                name="Winter feast at the watch-house",
                defaults={
                    "description": "Help cook for the watch once the larder is full.",
                    "cost": 1,
                    "held_by_goal": True,
                },
            )
            if not action.plain_entries().exists():
                DowntimeEntry.objects.create(action=action, label="A warm meal", weight=1, coins=50)
            plan_new_action(open_goal, action, gm)

    done, _ = ClubGoal.objects.get_or_create(
        club=club,
        name="Repair the watchtower road",
        defaults={
            "description": "Fill the ruts so carts reach the old watchtower.",
            "building": "road_out",
            "coins_needed": 600,
            "created_by": gm,
        },
    )
    if not done.gifts.exists():
        _gift(done, aria, coins=300)
        _gift(done, borin, coins=300)
    done.refresh_from_db()
    if done.status == ClubGoal.Status.FINISHED and not done.rewards.exists():
        key = next(
            (
                w.key
                for w in waiting_rewards(club, timezone.localdate())
                if w.kind == "location" and w.name == "Sunken Shrine"
            ),
            None,
        )
        if key:
            open_rewards(done, [key], gm, today=timezone.localdate())
