"""Tests for the goal_create and goal_update change kinds."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.services.changes import approve, propose, undo
from goals.models import ClubGoal, GoalGift, GoalReward
from quests.models import Quest
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("A120")]


def _create(conn, **kw):
    payload = {"name": "Bridge", "coins_needed": 500, "planned_rewards": []}
    payload.update(kw)
    return propose(conn, "goal_create", payload)[0]


def _goal(club, **kw):
    kw.setdefault("name", "Old goal")
    kw.setdefault("coins_needed", 100)
    return ClubGoal.objects.create(club=club, **kw)


def test_create_makes_goal_needs_and_holds_targets(gm_connection, club_admin, club, item):
    conn, _ = gm_connection
    shop = Shop.objects.create(club=club, name="Alchemist's hall")
    quest = Quest.objects.create(club=club, name="Slay rats")
    change = _create(
        conn,
        item_needs=[{"item_id": item.pk, "quantity": 3}],
        planned_rewards=[
            {"kind": "shop", "name": "alchemist's HALL"},
            {"kind": "quest", "quest_id": quest.pk},
        ],
    )
    assert change.payload["planned_rewards"][0] == {"kind": "shop", "shop_id": shop.pk}
    approve(change, club_admin)
    goal = ClubGoal.objects.get(club=club, name="Bridge")
    assert goal.item_needs.get().quantity == 3
    assert goal.rewards.count() == 2
    quest.refresh_from_db()
    assert quest.held_by_goal is True
    assert goal.street_position >= 1


def test_create_refusals(gm_connection, club, item):
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid):
        propose(conn, "goal_create", {"name": "X"})
    with pytest.raises(ChangeInvalid, match="Shop|shop"):
        _create(conn, planned_rewards=[{"kind": "shop", "name": "Nowhere"}])
    with pytest.raises(ChangeInvalid, match="bundle"):
        _create(conn, planned_rewards=[{"kind": "shop", "shop_ref": "$a"}])
    with pytest.raises(ChangeInvalid, match="once"):
        _create(
            conn,
            item_needs=[{"item_id": item.pk, "quantity": 1}, {"item_id": item.pk, "quantity": 2}],
        )


def test_create_pending_clash(gm_connection):
    conn, _ = gm_connection
    _create(conn)
    with pytest.raises(ChangeInvalid, match="pending"):
        _create(conn, name="bridge")


def test_ambiguous_name_names_the_kind(gm_connection, club):
    conn, _ = gm_connection
    Shop.objects.create(club=club, name="Twin")
    Shop.objects.create(club=club, name="twin")
    with pytest.raises(ChangeInvalid, match="shop"):
        _create(conn, planned_rewards=[{"kind": "shop", "name": "Twin"}])


def test_create_undo(gm_connection, club_admin, club):
    conn, _ = gm_connection
    quest = Quest.objects.create(club=club, name="Slay rats")
    change = _create(conn, planned_rewards=[{"kind": "quest", "quest_id": quest.pk}])
    approve(change, club_admin)
    undo(change, club_admin)
    assert not ClubGoal.objects.filter(club=club, name="Bridge").exists()
    quest.refresh_from_db()
    assert quest.held_by_goal is False


def test_create_undo_refused_when_changed_or_gifted(
    gm_connection, club_admin, club, game_master, character
):
    conn, _ = gm_connection
    change = _create(conn)
    approve(change, club_admin)
    goal = ClubGoal.objects.get(club=club, name="Bridge")
    goal.description = "edited"
    goal.save()
    with pytest.raises(ChangeNotUndoable, match="changed"):
        undo(change, club_admin)
    goal.description = ""
    goal.save()
    GoalGift.objects.create(goal=goal, character=character, coins=1)
    with pytest.raises(ChangeNotUndoable, match="gift"):
        undo(change, club_admin)


def test_update_changes_fields_and_replaces_planned(gm_connection, club_admin, club):
    conn, _ = gm_connection
    goal = _goal(club)
    old = Shop.objects.create(club=club, name="Old shop")
    new = Shop.objects.create(club=club, name="New shop")
    from django.utils import timezone

    from goals.rewards import plan_rewards

    plan_rewards(goal, [f"shop:{old.pk}"], club_admin, today=timezone.localdate())
    change = propose(
        conn,
        "goal_update",
        {
            "goal_id": goal.pk,
            "name": "New name",
            "planned_rewards": [{"kind": "shop", "shop_id": new.pk}],
        },
    )[0]
    labels = [
        r.label
        for r in __import__("agent_access.change_kinds", fromlist=["get"])
        .get("goal_update")
        .diff(change)
    ]
    assert "Opens when finished: Shop: New shop" in labels
    approve(change, club_admin)
    goal.refresh_from_db()
    assert goal.name == "New name"
    assert list(goal.rewards.values_list("shop_id", flat=True)) == [new.pk]
    undo(change, club_admin)
    goal.refresh_from_db()
    assert goal.name == "Old goal"
    assert list(goal.rewards.values_list("shop_id", flat=True)) == [old.pk]


def test_update_needs_locked_after_gift(gm_connection, club, character):
    conn, _ = gm_connection
    goal = _goal(club)
    GoalGift.objects.create(goal=goal, character=character, coins=1)
    with pytest.raises(ChangeInvalid, match="Needs are locked after the first gift."):
        propose(conn, "goal_update", {"goal_id": goal.pk, "coins_needed": 5})
    change = propose(conn, "goal_update", {"goal_id": goal.pk, "name": "Renamed"})[0]
    assert change.payload["name"] == "Renamed"


def test_update_refuses_closed_goal_and_no_need(gm_connection, club):
    conn, _ = gm_connection
    goal = _goal(club, status=ClubGoal.Status.CLOSED)
    with pytest.raises(ChangeInvalid, match="open"):
        propose(conn, "goal_update", {"goal_id": goal.pk, "name": "x"})
    goal = _goal(club, name="Other")
    with pytest.raises(ChangeInvalid, match="at least one need"):
        propose(conn, "goal_update", {"goal_id": goal.pk, "coins_needed": 0})


def test_update_undo_refused_when_changed(gm_connection, club_admin, club):
    conn, _ = gm_connection
    goal = _goal(club)
    change = propose(conn, "goal_update", {"goal_id": goal.pk, "name": "New"})[0]
    approve(change, club_admin)
    ClubGoal.objects.filter(pk=goal.pk).update(description="x")
    with pytest.raises(ChangeNotUndoable, match="changed"):
        undo(change, club_admin)
    assert GoalReward.objects.count() == 0
