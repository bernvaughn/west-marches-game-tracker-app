import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from downtime.models import DowntimeAction
from downtime.tests.test_action_for_goal import DATA
from goals.giving import give
from goals.models import ClubGoal, GoalReward
from ledger.services import LedgerService, Line
from quests.models import Quest
from shops.models import Shop

pytestmark = pytest.mark.django_db


@pytest.fixture
def goal(club, make_goal):
    return make_goal(club, coins=100)


def _new(club, goal):
    return reverse("goals:new_reward_action", args=[club.slug, goal.pk])


def _detail(club, goal):
    return reverse("goals:detail", args=[club.slug, goal.pk])


def _plan(club, goal):
    return reverse("goals:plan_rewards", args=[club.slug, goal.pk])


@pytest.mark.story("U1295")
def test_admin_sees_button_and_makes_a_planned_action(club, goal, login, club_admin):
    client = login(club_admin)
    assert "Make a new action for this goal" in client.get(_detail(club, goal)).content.decode()
    assert client.get(_new(club, goal)).status_code == 200
    response = client.post(_new(club, goal), DATA)
    assert response.status_code == 302 and response.url == _detail(club, goal)
    action = DowntimeAction.objects.get(name="Salvage")
    (reward,) = GoalReward.objects.filter(goal=goal)
    assert reward.downtime_action == action and reward.opened_at is None


@pytest.mark.story("U1296")
def test_new_action_is_hidden_until_the_goal_finishes(
    club, goal, login, club_admin, player, character
):
    today = timezone.localdate()
    login(club_admin).post(_new(club, goal), DATA)
    action = DowntimeAction.objects.get(name="Salvage")
    assert action.held_by_goal
    assert action not in DowntimeAction.objects.live_on(today)
    page = login(player).get(reverse("downtime:play", args=[club.slug])).content.decode()
    assert "Salvage" not in page
    LedgerService().record(character, "award", [Line(coins=1000)], actor=player)
    give(goal, character, coins=100, by=player)
    action.refresh_from_db()
    assert not action.held_by_goal
    assert action in DowntimeAction.objects.live_on(today)


@pytest.mark.story("U1297")
def test_a_game_master_and_a_player_cannot_make_one(club, goal, login, game_master, player):
    for user in (game_master, player):
        client = login(user)
        assert "Make a new action" not in client.get(_detail(club, goal)).content.decode()
        assert client.get(_new(club, goal)).status_code == 403
        assert client.post(_new(club, goal), DATA).status_code == 403
    assert not DowntimeAction.objects.filter(name="Salvage").exists()


@pytest.mark.story("U1297")
@pytest.mark.parametrize("status", [ClubGoal.Status.CLOSED, ClubGoal.Status.FINISHED])
def test_a_goal_that_is_not_open_makes_nothing(club, make_goal, login, club_admin, status):
    goal = make_goal(club, status=status)
    response = login(club_admin).post(_new(club, goal), DATA)
    assert response.status_code == 302 and response.url == _detail(club, goal)
    assert not DowntimeAction.objects.filter(name="Salvage").exists()


@pytest.mark.story("U1297")
def test_downtime_off_gives_404(club, goal, login, club_admin, club_features_off):
    club_features_off(club, "downtime")
    assert login(club_admin).get(_new(club, goal)).status_code == 404


@pytest.mark.story("U1298")
def test_planning_a_live_action_asks_first(club, goal, login, game_master):
    live = DowntimeAction.objects.create(club=club, name="Live Dig", cost=1)
    client = login(game_master)
    data = {"pick": [f"downtime:{live.pk}"]}
    response = client.post(_plan(club, goal), data)
    assert response.status_code == 200
    assert "Players cannot start Live Dig until the goal finishes." in response.content.decode()
    assert not GoalReward.objects.exists()
    response = client.post(_plan(club, goal), {**data, "confirm": "1"})
    assert response.status_code == 302
    assert GoalReward.objects.filter(goal=goal).count() == 1


@pytest.mark.story("U1298")
def test_other_picks_plan_without_asking(club, goal, login, game_master):
    later = timezone.localdate() + datetime.timedelta(days=5)
    action = DowntimeAction.objects.create(club=club, name="Soon", cost=1, start_date=later)
    quest = Quest.objects.create(club=club, name="Live Quest")
    shop = Shop.objects.create(
        club=club,
        name="Closed Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )
    keys = [f"downtime:{action.pk}", f"quest:{quest.pk}", f"shop:{shop.pk}"]
    response = login(game_master).post(_plan(club, goal), {"pick": keys})
    assert response.status_code == 302
    assert GoalReward.objects.filter(goal=goal).count() == 3
