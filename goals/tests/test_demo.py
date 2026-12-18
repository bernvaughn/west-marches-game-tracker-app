import pytest

from goals.models import Goal, GoalItemNeed, GoalReward, GoalGift, GoalRewardKey
from goals.services import (
    create_goal,
    create_goal_item_need,
    create_goal_gift,
    create_goal_reward,
    create_goal_reward_key,
    give_goal_gifts,
    open_rewards,
)
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


@pytest.mark.story("U625")
def test_goals_demo_rows():
    club = accounts_seed(seed_demo=True)
    # Open goal
    goal = create_goal(
        club=club,
        name="Stock the watch-house for winter",
        building_site="building_site",
        coins_needed=4000,
    )
    need = create_goal_item_need(
        goal=goal,
        item_name="Wolf pelt",
        quantity=4,
    )
    assert Goal.objects.filter(club=club).count() == 1
    assert GoalItemNeed.objects.filter(goal=goal).count() == 1
    assert need.quantity == 4

    # Finished goal
    goal2 = create_goal(
        club=club,
        name="Repair the watchtower road",
        building="road_out",
        coins_needed=600,
    )
    assert Goal.objects.filter(club=club).count() == 2
    # Gifts should be given
    give_goal_gifts(goal2, by=ACCOUNTS_MODELS["gm"])

    # Reward key should be opened
    assert GoalRewardKey.objects.filter(goal=goal2).exists()


@pytest.mark.story("U626")
def test_goals_second_seed_no_change():
    club = accounts_seed(seed_demo=True)
    initial_count = Goal.objects.filter(club=club).count()
    # Run seed again
    goals_seed.seed(club)
    final_count = Goal.objects.filter(club=club).count()
    assert initial_count == final_count