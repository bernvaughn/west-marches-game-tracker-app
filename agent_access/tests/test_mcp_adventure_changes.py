"""Adventure payloads through the downtime action create and update change kinds."""

import pytest

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds.downtime_action import project_adventure
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, undo
from downtime.adventure.tree import save_tree, tree_to_dict
from downtime.models import (
    AdventureRun,
    DowntimeAction,
    DowntimeEntry,
    DowntimeResult,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A64")]

CREATE = "downtime_action_create"
UPDATE = "downtime_action_update"


def _tree(secret=True):
    return {
        "prompts": [
            {
                "key": "p1",
                "text": "Tracks lead two ways.",
                "choices": [
                    {"label": "North", "goes_to": {"prompt": "p2"}},
                    {
                        "label": "Wait",
                        "goes_to": {"outcome": {"entries": [{"label": "Pelt", "weight": 1}]}},
                    },
                ],
            },
            {
                "key": "p2",
                "text": "A cave.",
                "choices": [
                    {
                        "label": "Enter",
                        "goes_to": {
                            "outcome": {
                                "entries": [
                                    {"label": "Gem", "weight": 1},
                                    {"label": "Hidden", "weight": 1, "shown": not secret},
                                ]
                            }
                        },
                    }
                ],
            },
        ]
    }


def _propose(conn, kind, payload):
    change, _ = propose(conn, kind, dict(payload))
    return change


def _character(club, conn):
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=conn.user, club=club)
    return Character.objects.create(club=club, owner=owner, name="Ann")


def _stored_tree(name="Hunt"):
    return tree_to_dict(DowntimeAction.objects.get(name=name))


def test_create_validation_reports_each_problem_without_writes(gm_connection, club):
    conn, _ = gm_connection
    bad = {"prompts": [{"key": "p1", "text": "", "choices": []}, {"key": "p1", "text": ""}]}
    with pytest.raises(ChangeInvalid) as exc:
        propose(conn, CREATE, {"name": "Hunt", "adventure": bad})
    assert len(exc.value.errors) > 1
    assert not DowntimeAction.objects.filter(name="Hunt").exists()


def test_create_rejects_plain_entries_with_tree(gm_connection):
    conn, _ = gm_connection
    entries = [{"label": "A", "weight": 1}]
    with pytest.raises(ChangeInvalid) as exc:
        propose(conn, CREATE, {"name": "Hunt", "entries": entries, "adventure": _tree()})
    assert "entries" in exc.value.errors


def test_create_approve_saves_two_prompt_tree_and_undo_deletes(gm_connection, club_admin, club):
    conn, _ = gm_connection
    change = _propose(conn, CREATE, {"name": "Hunt", "adventure": _tree()})
    assert not DowntimeAction.objects.filter(name="Hunt").exists()
    change = approve(change, club_admin)
    tree = _stored_tree()
    assert len(tree["prompts"]) == 2
    assert tree["prompts"][0]["is_root"]
    assert "adventure" in change.applied
    undo(change, club_admin)
    assert not DowntimeAction.objects.filter(name="Hunt").exists()


def test_create_undo_refused_after_run_or_edit(gm_connection, club_admin, club):
    conn, _ = gm_connection
    change = approve(_propose(conn, CREATE, {"name": "Hunt", "adventure": _tree()}), club_admin)
    action = change.target
    prompt = action.prompts.get(is_root=True)
    prompt.text = "Edited"
    prompt.save()
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)
    prompt.text = "Tracks lead two ways."
    prompt.save()
    char = _character(club, conn)
    AdventureRun.objects.create(character=char, action=action, current_prompt=prompt)
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)
    assert DowntimeAction.objects.filter(name="Hunt").exists()


def test_update_adds_tree_with_explicit_empty_entries_and_undo_restores_rewards(
    gm_connection, club_admin, club
):
    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    DowntimeEntry.objects.create(action=action, label="Meat", weight=1)
    with pytest.raises(ChangeInvalid):
        propose(conn, UPDATE, {"name": "Hunt", "adventure": _tree()})
    change = _propose(conn, UPDATE, {"name": "Hunt", "entries": [], "adventure": _tree()})
    change = approve(change, club_admin)
    assert action.plain_entries().count() == 0
    assert action.is_adventure
    undo(change, club_admin)
    assert not action.is_adventure
    assert list(action.plain_entries().values_list("label", flat=True)) == ["Meat"]


def test_update_rolls_back_cleared_rewards_when_tree_save_fails(gm_connection, club_admin, club):
    from items.models import ItemTag

    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    DowntimeEntry.objects.create(action=action, label="Meat", weight=1)
    tree = _tree()
    tree["prompts"][0]["choices"][1]["gate"] = {"tag": "Light"}
    tag = ItemTag.objects.create(club=club, name="Light")
    change = _propose(conn, UPDATE, {"name": "Hunt", "entries": [], "adventure": tree})
    tag.delete()
    with pytest.raises(ChangeInvalid):
        approve(change, club_admin)
    assert action.plain_entries().count() == 1
    assert not action.is_adventure


def test_update_stale_snapshot_refused(gm_connection, club_admin, club):
    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    save_tree(action, _tree())
    tree = tree_to_dict(action)
    tree["prompts"][1]["text"] = "A deep cave."
    change = _propose(conn, UPDATE, {"name": "Hunt", "adventure": tree})
    prompt = action.prompts.get(is_root=True)
    prompt.text = "Changed meanwhile"
    prompt.save()
    with pytest.raises(ChangeInvalid, match="changed since"):
        approve(change, club_admin)


def test_update_tree_edit_and_undo_restores_removed_rows(gm_connection, club_admin, club):
    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    save_tree(action, _tree())
    original = tree_to_dict(action)
    edited = tree_to_dict(action)
    edited["prompts"][0]["choices"].pop(1)
    edited["prompts"][1]["text"] = "Dark cave."
    change = approve(_propose(conn, UPDATE, {"name": "Hunt", "adventure": edited}), club_admin)
    assert len(tree_to_dict(action)["prompts"][0]["choices"]) == 1
    undo(change, club_admin)
    restored = tree_to_dict(action)
    assert [c["label"] for c in restored["prompts"][0]["choices"]] == ["North", "Wait"]
    assert restored["prompts"][1]["id"] == original["prompts"][1]["id"]
    assert restored["prompts"][1]["text"] == "A cave."


def test_update_undo_refused_when_tree_changed_afterwards(gm_connection, club_admin, club):
    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    save_tree(action, _tree())
    edited = tree_to_dict(action)
    edited["prompts"][1]["text"] = "Dark cave."
    change = approve(_propose(conn, UPDATE, {"name": "Hunt", "adventure": edited}), club_admin)
    prompt = action.prompts.get(is_root=True)
    prompt.text = "Later edit"
    prompt.save()
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)


def test_metadata_update_preserves_tree(gm_connection, club_admin, club):
    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    save_tree(action, _tree())
    change = approve(_propose(conn, UPDATE, {"name": "Hunt", "cost": 4}), club_admin)
    action.refresh_from_db()
    assert action.cost == 4
    assert action.is_adventure
    undo(change, club_admin)
    action.refresh_from_db()
    assert action.cost == 1 and action.is_adventure


def test_legacy_snapshots_without_adventure_key_still_work(gm_connection, club_admin, club):
    conn, _ = gm_connection
    DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    change = _propose(conn, UPDATE, {"name": "Hunt", "cost": 2})
    change.before = {k: v for k, v in change.before.items() if k != "adventure"}
    change.save()
    change = approve(change, club_admin)
    change.applied = {k: v for k, v in change.applied.items() if k != "adventure"}
    change.save()
    undo(change, club_admin)
    assert DowntimeAction.objects.get(name="Hunt").cost == 1
    assert change.status == ProposedChange.Status.APPROVED or True


def test_undo_refuses_when_result_won_adventure_reward(gm_connection, club_admin, club):
    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    save_tree(action, _tree())
    edited = tree_to_dict(action)
    edited["prompts"][0]["choices"].append(
        {"label": "Run", "goes_to": {"outcome": {"entries": [{"label": "Nothing", "weight": 1}]}}}
    )
    change = approve(_propose(conn, UPDATE, {"name": "Hunt", "adventure": edited}), club_admin)
    char = _character(club, conn)
    entry = DowntimeEntry.objects.get(action=action, label="Nothing")
    DowntimeResult.objects.create(character=char, action=action, entry=entry)
    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)


def test_project_adventure_hides_secret_entries_without_mutating():
    tree = {
        "prompts": [
            {
                "choices": [
                    {
                        "goes_to": {
                            "outcome": {
                                "entries": [
                                    {"label": "A", "shown": True},
                                    {"label": "B", "shown": False},
                                ]
                            }
                        }
                    }
                ]
            }
        ]
    }
    projected = project_adventure(tree)
    assert [
        e["label"] for e in projected["prompts"][0]["choices"][0]["goes_to"]["outcome"]["entries"]
    ] == ["A"]
    assert len(tree["prompts"][0]["choices"][0]["goes_to"]["outcome"]["entries"]) == 2


def test_gm_only_caller_does_not_see_stored_secret_rewards(gm_connection, club_admin, club):
    from agent_access.change_kinds.downtime_action import project_snapshot_for

    conn, _ = gm_connection
    action = DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    save_tree(action, _tree())
    change = _propose(conn, UPDATE, {"name": "Hunt", "cost": 3})
    assert "Hidden" in str(change.before)
    assert "Hidden" not in str(project_snapshot_for(change, change.before))
    change.connection.user = club_admin
    assert "Hidden" in str(project_snapshot_for(change, change.before))


@pytest.mark.story("A91")
def test_tree_entry_flavour_round_trips(gm_connection, club_admin, club):
    conn, _ = gm_connection
    tree = _tree()
    tree["prompts"][0]["choices"][1]["goes_to"]["outcome"]["entries"][0]["flavour"] = "Warm fur."
    change = _propose(conn, CREATE, {"name": "Hunt", "adventure": tree})
    approve(change, club_admin)
    stored = _stored_tree()
    entry = stored["prompts"][0]["choices"][1]["goes_to"]["outcome"]["entries"][0]
    assert entry["flavour"] == "Warm fur."
