import datetime
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from downtime.models import DowntimeAction
from goals.giving import give
from goals.models import ClubGoal, GoalReward
from goals.rewards import (
    RewardError,
    open_rewards,
    plan_rewards,
    plannable_rewards,
    planned_rewards,
    unplan_reward,
)
from ledger.services import LedgerService, Line
from map.models import HexMap, Location, Tile
from quests.models import Quest
from shops.models import Shop
from shops.services import open_shops

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def later():
    return timezone.localdate() + datetime.timedelta(days=5)


def _shop(club):
    return Shop.objects.create(
        club=club,
        name="Closed Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )


@pytest.fixture
def world(club, later):
    hex_map = HexMap.objects.create(club=club, name="Map")
    tile = Tile.objects.create(map=hex_map, q=1, r=2)
    return {
        "shop": _shop(club),
        "quest": Quest.objects.create(club=club, name="Future Quest", start_date=later),
        "action": DowntimeAction.objects.create(
            club=club, name="Future Action", cost=1, start_date=later
        ),
        "location": Location.objects.create(tile=tile, name="Hidden Ruin"),
    }


@pytest.fixture
def keys(world):
    return [
        f"shop:{world['shop'].pk}",
        f"quest:{world['quest'].pk}",
        f"downtime:{world['action'].pk}",
        f"location:{world['location'].pk}",
    ]


@pytest.fixture
def goal(club, make_goal):
    return make_goal(club, coins=100)


@pytest.mark.story("U870")
def test_plan_holds_targets(goal, world, keys, game_master):
    today = timezone.localdate()
    plan_rewards(goal, keys, game_master, today=today)
    rows = GoalReward.objects.filter(goal=goal)
    assert rows.count() == 4
    assert all(r.opened_at is None and r.planned_by == game_master for r in rows)
    world["quest"].refresh_from_db()
    world["action"].refresh_from_db()
    assert world["quest"].held_by_goal and world["action"].held_by_goal
    assert plannable_rewards(goal, today) == []
    assert len(planned_rewards(goal)) == 4


@pytest.mark.story("U870")
def test_plan_all_or_nothing(goal, world, keys, game_master):
    with pytest.raises(RewardError):
        plan_rewards(goal, [keys[0], "quest:999999"], game_master, today=timezone.localdate())
    assert GoalReward.objects.count() == 0


@pytest.mark.story("U870")
def test_plan_needs_an_open_goal(club, make_goal, keys, game_master):
    for status in (ClubGoal.Status.CLOSED, ClubGoal.Status.FINISHED):
        goal = make_goal(club, status=status)
        with pytest.raises(RewardError):
            plan_rewards(goal, keys[:1], game_master, today=timezone.localdate())


@pytest.mark.story("U870")
def test_target_planned_on_another_goal_is_refused(club, goal, make_goal, keys, game_master):
    today = timezone.localdate()
    plan_rewards(goal, keys[:2], game_master, today=today)
    other = make_goal(club, "Other", coins=5)
    assert [w.key for w in plannable_rewards(other, today)] == keys[2:]
    with pytest.raises(RewardError):
        plan_rewards(other, keys[:1], game_master, today=today)


@pytest.mark.story("U870")
def test_plannable_leaves_out_ended_archived_and_off(club, goal, world, club_features_off):
    today = timezone.localdate()
    world["quest"].end_date = today - datetime.timedelta(days=1)
    world["quest"].start_date = None
    world["quest"].save()
    world["location"].tile.map.archived = True
    world["location"].tile.map.save()
    kinds = {w.kind for w in plannable_rewards(goal, today)}
    assert "quest" not in kinds and "location" not in kinds


@pytest.mark.story("U870")
def test_live_quest_gets_the_live_hint(club, goal):
    Quest.objects.create(club=club, name="Live")
    (row,) = plannable_rewards(goal, timezone.localdate())
    assert row.hint == "Live now. Planning hides it until the goal finishes."


@pytest.mark.story("U870")
def test_unplan_clears_hold_on_open_and_closed(club, goal, world, keys, game_master):
    plan_rewards(goal, keys[1:2], game_master, today=timezone.localdate())
    (row,) = GoalReward.objects.filter(goal=goal)
    ClubGoal.objects.filter(pk=goal.pk).update(status=ClubGoal.Status.CLOSED)
    unplan_reward(goal, row.pk)
    world["quest"].refresh_from_db()
    assert not world["quest"].held_by_goal
    assert GoalReward.objects.count() == 0
    with pytest.raises(RewardError):
        unplan_reward(goal, row.pk)


@pytest.fixture
def giver(character, player):
    LedgerService().record(character, "award", [Line(coins=1000)], actor=player)
    return character


@pytest.mark.story("U871")
def test_finishing_gift_opens_everything(club, goal, world, keys, game_master, giver, player):
    with patch.object(timezone, "now", return_value=timezone.now()):
        today = timezone.localdate()
        plan_rewards(goal, keys, game_master, today=today)
        result = give(goal, giver, coins=100, by=player)
    assert result.finished and len(result.opened) == 4
    rows = GoalReward.objects.filter(goal=goal)
    assert all(r.opened_at is not None and r.opened_by is None for r in rows)
    assert open_shops(club, today).filter(pk=world["shop"].pk).exists()
    for key in ("quest", "action"):
        world[key].refresh_from_db()
        assert world[key].status_on(today) == "live"
    world["location"].refresh_from_db()
    assert world["location"].revealed_to_club


@pytest.mark.story("U871")
def test_unfinished_gift_opens_nothing(goal, world, keys, game_master, giver, player):
    plan_rewards(goal, keys, game_master, today=timezone.localdate())
    result = give(goal, giver, coins=50, by=player)
    assert not result.finished and result.opened == ()
    assert GoalReward.objects.filter(opened_at__isnull=True).count() == 4


@pytest.mark.story("U871")
def test_failure_in_open_planned_rolls_back_the_gift(
    goal, world, keys, game_master, giver, player, monkeypatch
):
    plan_rewards(goal, keys, game_master, today=timezone.localdate())

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr("goals.giving.open_planned", boom)
    with pytest.raises(RuntimeError):
        give(goal, giver, coins=100, by=player)
    goal.refresh_from_db()
    assert goal.status == ClubGoal.Status.OPEN
    assert goal.gifts.count() == 0


@pytest.mark.story("U871")
def test_gm_can_still_open_more_by_hand(club, goal, world, keys, game_master, giver, player):
    today = timezone.localdate()
    plan_rewards(goal, keys[:1], game_master, today=today)
    give(goal, giver, coins=100, by=player)
    made = open_rewards(goal, keys[1:2], game_master, today=today)
    assert len(made) == 1


@pytest.mark.story("U870")
def test_gm_plans_and_removes_through_the_views(club, goal, world, keys, login, game_master):
    client = login(game_master)
    page = reverse("goals:detail", args=[club.slug, goal.pk])
    html = client.get(page).content.decode()
    assert "Opens when the goal finishes" in html
    client.post(reverse("goals:plan_rewards", args=[club.slug, goal.pk]), {"pick": keys[1:2]})
    assert GoalReward.objects.filter(goal=goal).count() == 1
    html = client.get(page).content.decode()
    assert "Future Quest" in html and "Remove" in html
    (row,) = GoalReward.objects.filter(goal=goal)
    client.post(reverse("goals:unplan_reward", args=[club.slug, goal.pk, row.pk]))
    assert GoalReward.objects.count() == 0


@pytest.mark.story("U870")
def test_player_sees_no_planned_section_and_cannot_plan(
    club, goal, world, keys, login, player, game_master
):
    plan_rewards(goal, keys[:1], game_master, today=timezone.localdate())
    client = login(player)
    html = client.get(reverse("goals:detail", args=[club.slug, goal.pk])).content.decode()
    assert "Opens when the goal finishes" not in html
    resp = client.post(
        reverse("goals:plan_rewards", args=[club.slug, goal.pk]), {"pick": keys[1:2]}
    )
    assert resp.status_code == 403
    (row,) = GoalReward.objects.filter(goal=goal)
    resp = client.post(reverse("goals:unplan_reward", args=[club.slug, goal.pk, row.pk]))
    assert resp.status_code == 403


@pytest.mark.story("U871")
def test_give_view_message_names_what_opened(
    club, goal, world, keys, login, player, game_master, giver
):
    plan_rewards(goal, keys[1:2], game_master, today=timezone.localdate())
    client = login(player)
    resp = client.post(
        reverse("goals:give", args=[club.slug, goal.pk]),
        {"character": giver.pk, "coins_gp": "1"},
        follow=True,
    )
    text = " ".join(str(m) for m in resp.context["messages"])
    assert "It opened: Quest: Future Quest." in text


@pytest.mark.story("U2504")
def test_goal_queries(club, goal, login, game_master, django_assert_num_queries):
    client = login(game_master)
    url = reverse("goals:detail", args=[club.slug, goal.pk])
    client.get(url)
    with django_assert_num_queries(26):
        assert client.get(url).status_code == 200


@pytest.mark.story("U2504")
def test_evening_goal_completion(club, goal, game_master, giver, player, login):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    tomorrow = datetime.date(2027, 1, 2)
    quest = Quest.objects.create(club=club, name="Scout", start_date=tomorrow)
    moment = datetime.datetime(2027, 1, 2, 1, tzinfo=datetime.UTC)
    with patch("django.utils.timezone.now", return_value=moment):
        client = login(game_master)
        response = client.post(
            reverse("goals:plan_rewards", args=[club.slug, goal.pk]),
            {"pick": [f"quest:{quest.pk}"]},
        )
        assert response.status_code == 302
        result = give(goal, giver, coins=100, by=player)
        assert len(result.opened) == 1
        quest.refresh_from_db()
        assert quest.start_date == datetime.date(2027, 1, 1)
