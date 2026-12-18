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
from .services import seed as goals_seed


def seed(club):
    # Open goal: Stock the watch-house for winter
    goal = create_goal(
        club=club,
        name="Stock the watch-house for winter",
        building_site="building_site",
        coins_needed=4000,
    )
    # Goal item need: Wolf pelt x4
    create_goal_item_need(
        goal=goal,
        item_name="Wolf pelt",
        quantity=4,
    )
    # Gifts (only when goal.gifts is empty)
    give_goal_gifts(goal, by=accounts_demo.gm)  # Using gm as the giver

    # Finished goal: Repair the watchtower road
    goal2 = create_goal(
        club=club,
        name="Repair the watchtower road",
        building="road_out",
        coins_needed=600,
    )
    # Gifts for finished goal
    give_goal_gifts(goal2, by=accounts_demo.gm)

    # Reward: when the goal is finished and rewards are empty, open key location:Old Watchtower pk
    # Check that the key is in waiting_rewards before opening.
    if not goal2.rewards.exists():
        # Ensure the key exists in waiting_rewards for today
        from goals.services import waiting_rewards
        if waiting_rewards(club, settings.TZ_DATE) and "Old Watchtower" in waiting_rewards(club, settings.TZ_DATE):
            open_rewards(goal2, by=accounts_demo.gm)

    return None