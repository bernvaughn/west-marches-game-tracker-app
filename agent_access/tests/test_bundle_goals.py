"""Tests for goals in bundles (A121): a goal and the things it plans as rewards."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable
from agent_access.change_kinds.bundle import approve_child, flat_to_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from downtime.models import DowntimeAction
from goals.models import ClubGoal, GoalReward
from items.models import Item
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("A121")]


def _children(**goal_extra):
    goal = {
        "name": "Build the alchemist's hall",
        "coins_needed": 500,
        "item_needs": [{"item_ref": "$beam", "quantity": 2}],
        "planned_rewards": [
            {"kind": "downtime", "downtime_action_ref": "$action"},
            {"kind": "quest", "quest_ref": "$quest"},
        ],
    }
    goal.update(goal_extra)
    return [
        {"temp_id": "$beam", "kind": "item_create", "payload": {"name": "Beam", "value_cp": 10}},
        {
            "temp_id": "$action",
            "kind": "downtime_action_create",
            "payload": {"name": "Brew potions", "entries": [{"label": "Brew", "coins": 5}]},
        },
        {
            "temp_id": "$quest",
            "kind": "quest_create",
            "payload": {
                "name": "Fetch herbs",
                "requirements": [{"item_ref": "$beam", "quantity": 1}],
                "rewards": [{"coins": 5}],
            },
        },
        {"temp_id": "$goal", "kind": "goal_create", "payload": goal},
    ]


def test_one_approval_creates_goal_and_holds_new_targets(gm_connection, club_admin, club):
    conn, _ = gm_connection
    change, _ = propose_bundle_svc(conn, _children())
    approve(change, club_admin)
    goal = ClubGoal.objects.get(club=club, name="Build the alchemist's hall")
    assert goal.item_needs.get().item.name == "Beam"
    assert DowntimeAction.objects.get(name="Brew potions").held_by_goal
    assert Quest.objects.get(name="Fetch herbs").held_by_goal
    rows = goal.rewards.all()
    assert rows.count() == 2
    assert all(r.opened_at is None for r in rows)


def test_goal_with_shop_ref(gm_connection, club_admin, club):
    conn, _ = gm_connection
    children = [
        {
            "temp_id": "$shop",
            "kind": "shop_create",
            "payload": {"name": "Alchemist", "keeper_name": "Ada", "building": "general_store"},
        },
        {
            "temp_id": "$goal",
            "kind": "goal_create",
            "payload": {
                "name": "Hall",
                "coins_needed": 5,
                "planned_rewards": [{"kind": "shop", "shop_ref": "$shop"}],
            },
        },
    ]
    change, _ = propose_bundle_svc(conn, children)
    approve(change, club_admin)
    goal = ClubGoal.objects.get(club=club, name="Hall")
    assert goal.rewards.get().shop.name == "Alchemist"


def test_planned_reward_points_at_existing_by_id_and_name(gm_connection, club_admin, club):
    conn, _ = gm_connection
    quest = Quest.objects.create(club=club, name="Old quest")
    action = DowntimeAction.objects.create(club=club, name="Old action", cost=1)
    children = [
        {
            "temp_id": "$goal",
            "kind": "goal_create",
            "payload": {
                "name": "Hall",
                "coins_needed": 5,
                "planned_rewards": [
                    {"kind": "quest", "quest_id": quest.pk},
                    {"kind": "downtime", "name": "old ACTION"},
                ],
            },
        }
    ]
    change, _ = propose_bundle_svc(conn, children)
    approve(change, club_admin)
    goal = ClubGoal.objects.get(club=club, name="Hall")
    assert goal.rewards.count() == 2
    quest.refresh_from_db()
    action.refresh_from_db()
    assert quest.held_by_goal and action.held_by_goal


def test_goal_update_child_plans_new_target(gm_connection, club_admin, club, item):
    conn, _ = gm_connection
    goal = ClubGoal.objects.create(club=club, name="Old", coins_needed=100)
    children = [
        {
            "temp_id": "$quest",
            "kind": "quest_create",
            "payload": {
                "name": "New quest",
                "requirements": [{"item_id": item.pk, "quantity": 1}],
                "rewards": [{"coins": 5}],
            },
        },
        {
            "temp_id": "$up",
            "kind": "goal_update",
            "payload": {
                "goal_id": goal.pk,
                "planned_rewards": [{"kind": "quest", "quest_ref": "$quest"}],
            },
        },
    ]
    change, _ = propose_bundle_svc(conn, children)
    approve(change, club_admin)
    assert goal.rewards.get().quest.name == "New quest"


def test_target_alone_cannot_approve(gm_connection, club_admin, club):
    conn, _ = gm_connection
    change, _ = propose_bundle_svc(conn, _children())
    quest_child = change.children.get(temp_id="$quest")
    with pytest.raises(ChangeNotApplicable) as exc:
        approve_child(quest_child, club_admin)
    assert "Build the alchemist's hall" in str(exc.value)
    assert not Quest.objects.filter(name="Fetch herbs").exists()


def test_approving_goal_child_approves_targets_with_it(gm_connection, club_admin, club):
    conn, _ = gm_connection
    change, _ = propose_bundle_svc(conn, _children())
    # The goal waits for its item need, as for any ref.
    goal_child = change.children.get(temp_id="$goal")
    with pytest.raises(ChangeNotApplicable) as exc:
        approve_child(goal_child, club_admin)
    assert "Waiting for: Beam" in str(exc.value)
    approve_child(change.children.get(temp_id="$beam"), club_admin)
    approve_child(goal_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert Quest.objects.get(name="Fetch herbs").held_by_goal
    assert DowntimeAction.objects.get(name="Brew potions").held_by_goal
    assert change.children.filter(status=ProposedChange.Status.PENDING).count() == 0


def test_undo_frees_targets(gm_connection, club_admin, club):
    conn, _ = gm_connection
    change, _ = propose_bundle_svc(conn, _children())
    approve(change, club_admin)
    undo(change, club_admin)
    assert not ClubGoal.objects.filter(club=club).exists()
    assert not GoalReward.objects.exists()
    assert not Quest.objects.filter(name="Fetch herbs").exists()
    assert not Item.objects.filter(name="Beam").exists()


def test_validation_errors(gm_connection):
    conn, _ = gm_connection
    wrong = _children(planned_rewards=[{"kind": "quest", "quest_ref": "$action"}])
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(conn, wrong)
    assert "downtime_action, not a quest" in str(exc.value)
    both = _children(planned_rewards=[{"kind": "quest", "quest_id": 1, "quest_ref": "$quest"}])
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(conn, both)
    assert "both quest_id and quest_ref" in str(exc.value)
    forward = _children()
    forward.insert(0, forward.pop())
    with pytest.raises(ChangeInvalid):
        propose_bundle_svc(conn, forward)


def test_flat_goals_become_children():
    children = flat_to_children(
        {
            "goals": [
                {"name": "A", "coins_needed": 1},
                {"kind": "goal_update", "temp_id": "$up", "goal_id": 3, "coins_needed": 2},
            ]
        }
    )
    assert [(c["temp_id"], c["kind"]) for c in children] == [
        ("$goal1", "goal_create"),
        ("$up", "goal_update"),
    ]
    with pytest.raises(ChangeInvalid):
        flat_to_children({"goals": [{"kind": "item_create"}]})
