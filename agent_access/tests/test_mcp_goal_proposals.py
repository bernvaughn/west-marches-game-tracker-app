"""A120: agents propose a goal or a change to an open goal."""

import pytest

from agent_access.mcp.server import server
from goals.models import ClubGoal, GoalReward
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("A120")]


def test_propose_goal_files_pending_change_only(gm_connection, call, club):
    _, secret = gm_connection
    quest = Quest.objects.create(club=club, name="Slay rats")
    err, res = call(
        secret,
        "propose_goal",
        name="Bridge",
        coins_needed=500,
        planned_rewards=[{"kind": "quest", "name": "slay RATS"}],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "goal_create"
    assert data["status"] == "pending"
    assert data["payload"]["planned_rewards"] == [{"kind": "quest", "quest_id": quest.pk}]
    assert not ClubGoal.objects.filter(club=club).exists()
    assert not GoalReward.objects.exists()


def test_propose_goal_bad_reward_name(gm_connection, call):
    _, secret = gm_connection
    err, _ = call(
        secret,
        "propose_goal",
        name="Bridge",
        coins_needed=5,
        planned_rewards=[{"kind": "quest", "name": "Nope"}],
    )
    assert err


def test_propose_goal_repeats_return_pending(gm_connection, call):
    _, secret = gm_connection
    _, first = call(secret, "propose_goal", name="Bridge", coins_needed=5, idempotency_key="k1")
    first = first["structuredContent"]
    _, by_name = call(secret, "propose_goal", name="bridge", coins_needed=9)
    _, by_key = call(secret, "propose_goal", name="Other", coins_needed=5, idempotency_key="k1")
    for res in (by_name, by_key):
        data = res["structuredContent"]
        assert data["created"] is False
        assert data["proposed_change_id"] == first["proposed_change_id"]


def test_propose_goal_update(gm_connection, call, club):
    _, secret = gm_connection
    goal = ClubGoal.objects.create(club=club, name="Old", coins_needed=100)
    err, res = call(secret, "propose_goal_update", goal_id=goal.pk, coins_needed=200)
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == "goal_update"
    goal.refresh_from_db()
    assert goal.coins_needed == 100
    _, again = call(secret, "propose_goal_update", goal_id=goal.pk, description="x")
    assert again["structuredContent"]["created"] is False
    assert again["structuredContent"]["proposed_change_id"] == data["proposed_change_id"]


def test_propose_goal_update_needs_a_field(gm_connection, call, club):
    _, secret = gm_connection
    goal = ClubGoal.objects.create(club=club, name="Old", coins_needed=100)
    err, _ = call(secret, "propose_goal_update", goal_id=goal.pk)
    assert err


def test_docstrings_explain_planned_rewards(call, gm_connection):
    _, secret = gm_connection
    tools = {t.name: t.description for t in _tools()}
    for name in ("propose_goal", "propose_goal_update"):
        text = tools[name]
        assert "copper" in text
        assert "opens by itself when the goal finishes" in text
    _, res = call(secret, "describe_mcp", topic="goals")
    assert "open by themselves when the goal finishes" in str(res)


def _tools():
    from asgiref.sync import async_to_sync

    return async_to_sync(server.list_tools)()
