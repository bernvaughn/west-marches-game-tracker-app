import pytest
from django.core.management import call_command

from accounts.models import Club
from goals import demo
from goals.models import ClubGoal, GoalGift, GoalReward

pytestmark = [pytest.mark.story("U639"), pytest.mark.django_db]


def test_goals_are_seeded_once():
    call_command("seed_demo")
    open_goal = ClubGoal.objects.get(status=ClubGoal.Status.OPEN)
    assert open_goal.coins_needed == 4000
    assert open_goal.item_needs.count() == 1
    assert open_goal.gifts.values("character").distinct().count() == 2
    done = ClubGoal.objects.get(status=ClubGoal.Status.FINISHED)
    assert done.rewards.count() == 1
    counts = (ClubGoal.objects.count(), GoalGift.objects.count(), GoalReward.objects.count())
    demo.seed(Club.objects.get(slug="demo"))
    assert (
        ClubGoal.objects.count(),
        GoalGift.objects.count(),
        GoalReward.objects.count(),
    ) == counts
