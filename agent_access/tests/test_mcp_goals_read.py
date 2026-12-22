"""A119: agents read club goals."""

import pytest
from django.utils import timezone

from accounts.features import set_feature
from agent_access.mcp import tools_goals
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.tokens import create_token
from goals.models import ClubGoal, GoalReward
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("A119")]


def _ctx(user, club):
    conn = create_token(user, club, "Agent")
    return AgentContext(connection=conn, user=user, club=club)


@pytest.fixture
def gm_ctx(club, game_master):
    return _ctx(game_master, club)


@pytest.fixture
def admin_ctx(club, club_admin):
    return _ctx(club_admin, club)


@pytest.fixture
def player_ctx(club, player):
    return _ctx(player, club)


@pytest.fixture
def goal(club):
    g = ClubGoal.objects.create(club=club, name="Bridge", description="Fix it", coins_needed=100)
    q1 = Quest.objects.create(club=club, name="Opened quest")
    q2 = Quest.objects.create(club=club, name="Planned quest")
    GoalReward.objects.create(goal=g, kind="quest", quest=q1)
    GoalReward.objects.create(
        goal=g, kind="quest", quest=q2, opened_at=None, planned_at=timezone.now()
    )
    return g


def test_list_filters_status_and_pages(gm_ctx, club):
    ClubGoal.objects.create(club=club, name="A")
    ClubGoal.objects.create(club=club, name="B")
    ClubGoal.objects.create(club=club, name="C", status="finished")
    ClubGoal.objects.create(club=club, name="D", status="closed")
    assert [g["name"] for g in tools_goals.list_goals(gm_ctx)["goals"]] == ["A", "B"]
    assert [g["name"] for g in tools_goals.list_goals(gm_ctx, status="finished")["goals"]] == ["C"]
    assert [g["name"] for g in tools_goals.list_goals(gm_ctx, status="closed")["goals"]] == ["D"]
    page = tools_goals.list_goals(gm_ctx, status="all", limit=3)
    assert (page["total"], page["has_more"], len(page["goals"])) == (4, True, 3)
    with pytest.raises(ToolError, match="Unknown status"):
        tools_goals.list_goals(gm_ctx, status="bogus")


def test_get_goal_returns_every_field(gm_ctx, goal):
    data = tools_goals.get_goal(gm_ctx, goal_id=goal.pk)
    assert data["id"] == goal.pk
    assert data["name"] == "Bridge"
    assert data["description"] == "Fix it"
    assert data["building"] == {"key": goal.building, "label": goal.get_building_display()}
    assert data["street_position"] == goal.street_position
    assert data["status"] == "open"
    assert data["created"]
    assert data["finished_at"] is None and data["closed_at"] is None
    assert data["percent"] == 0
    assert data["needs"] == [
        {
            "kind": "coins",
            "label": "Coins",
            "item_id": None,
            "needed": 100,
            "given": 0,
            "remaining": 100,
            "met": False,
        }
    ]
    assert [(r["kind"], r["name"]) for r in data["opened_rewards"]] == [("quest", "Opened quest")]
    assert data["opened_rewards"][0]["opened_at"]
    planned = data["planned_rewards"]
    assert [(r["kind"], r["name"]) for r in planned] == [("quest", "Planned quest")]
    assert planned[0]["planned_at"]


def test_get_goal_of_another_club_is_not_found(gm_ctx, other_club):
    other = ClubGoal.objects.create(club=other_club, name="Foreign")
    with pytest.raises(ToolError, match="No goal"):
        tools_goals.get_goal(gm_ctx, goal_id=other.pk)


def test_planned_rewards_show_to_gm_and_admin_only(gm_ctx, admin_ctx, player_ctx, goal):
    assert "planned_rewards" in tools_goals.get_goal(gm_ctx, goal_id=goal.pk)
    assert "planned_rewards" in tools_goals.get_goal(admin_ctx, goal_id=goal.pk)
    assert "planned_rewards" not in tools_goals.get_goal(player_ctx, goal_id=goal.pk)
    for row in tools_goals.list_goals(player_ctx)["goals"]:
        assert "planned_rewards" not in row
    for row in tools_goals.list_goals(gm_ctx)["goals"]:
        assert "planned_rewards" in row


def test_feature_off_refuses_both_tools(call, gm_connection, club, goal):
    _, secret = gm_connection
    set_feature(club, "goals", False)
    for name, args in (("list_goals", {}), ("get_goal", {"goal_id": goal.pk})):
        err, res = call(secret, name, **args)
        assert err
        assert "off" in str(res["content"]).lower()


def test_describe_mcp_names_both_tools(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "describe_mcp", topic="goals")
    assert not err
    text = str(res)
    assert "list_goals" in text and "get_goal" in text and "planned reward" in text
