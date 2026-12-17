"""Tests for downtime action change kinds (create/update/retire) and MCP tools.

Reuses the ProposedChange model, registry, and services from the shops story.
Nothing changes before a club admin approves a proposal.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, reject, undo
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeResult
from items.models import Item

pytestmark = [pytest.mark.django_db]


def _today():
    return timezone.localdate()


CREATE_KIND = "downtime_action_create"
UPDATE_KIND = "downtime_action_update"
RETIRE_KIND = "downtime_action_retire"


def _make_action(club, name="Work at a bakery", **kw):
    defaults = {
        "name": name,
        "description": "Knead dough.",
        "cost": 1,
        "start_date": None,
        "end_date": None,
    }
    defaults.update(kw)
    return DowntimeAction.objects.create(club=club, **defaults)


def _propose(conn, kind, payload, key=None):
    return propose(conn, kind, dict(payload), idempotency_key=key)


# =============================================================================
# Validation: create
# =============================================================================


def test_validate_create_valid(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    cleaned = validate(conn.club, {"name": "Work at a bakery"})
    assert cleaned == {
        "name": "Work at a bakery",
        "building": "inn",
        "description": "",
        "cost": 1,
        "start_date": None,
        "end_date": None,
        "entries": [],
    }


def test_validate_create_defaults_filled(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Bakery",
            "description": "Fresh bread.",
            "cost": 3,
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
        },
    )
    assert cleaned["cost"] == 3
    assert cleaned["start_date"] == "2026-01-01"
    assert cleaned["end_date"] == "2026-12-31"
    assert "club" not in cleaned


def test_validate_create_unknown_key(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "bogus": 1})
    assert "bogus" in str(exc.value)


def test_validate_create_blank_name(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "   "})
    assert "name" in exc.value.errors


def test_validate_create_name_over_200(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "x" * 201})
    assert "name" in exc.value.errors


def test_validate_create_description_over_5000(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "description": "x" * 5001})
    assert "description" in exc.value.errors


def test_validate_create_cost_zero(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "cost": 0})
    assert "cost" in exc.value.errors


def test_validate_create_cost_not_number(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "cost": "lots"})
    assert "cost" in exc.value.errors


def test_validate_create_end_before_start(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Bakery", "start_date": "2026-12-31", "end_date": "2026-01-01"},
        )
    assert "end_date" in exc.value.errors


def test_validate_create_active_name_clash(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    _make_action(club, "Bakery")  # active (no dates)
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "BAKERY"})  # case-insensitive
    assert "already exists" in str(exc.value).lower()
    assert "name" in exc.value.errors


def test_validate_create_ended_name_allowed(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    _make_action(club, "Bakery", end_date=_today() - timedelta(days=1))  # ended
    cleaned = validate(conn.club, {"name": "Bakery"})
    assert cleaned["name"] == "Bakery"


def test_validate_create_other_club_clash_allowed(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    _make_action(other_club, "Bakery")  # active in the other club
    cleaned = validate(conn.club, {"name": "Bakery"})
    assert cleaned["name"] == "Bakery"


# =============================================================================
# Validation: entries (create)
# =============================================================================


def test_validate_create_entries_valid(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Bakery",
            "entries": [
                {"label": "Shift", "weight": 2, "coins": 10},
                {"label": "Loot", "weight": 1, "items": [{"item_id": item.pk, "quantity": 2}]},
            ],
        },
    )
    assert cleaned["entries"] == [
        {"label": "Shift", "weight": 2, "coins": 10, "items": []},
        {"label": "Loot", "weight": 1, "coins": 0, "items": [{"item_id": item.pk, "quantity": 2}]},
    ]


def test_validate_create_entries_defaults_empty(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    cleaned = validate(conn.club, {"name": "Bakery"})
    assert cleaned["entries"] == []


def test_validate_create_entries_weight_zero(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "Shift", "weight": 0}]})
    assert "entries[0].weight" in exc.value.errors


def test_validate_create_entries_coins_negative(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "Shift", "coins": -1}]})
    assert "entries[0].coins" in exc.value.errors


def test_validate_create_entries_quantity_zero(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Bakery",
                "entries": [{"label": "Loot", "items": [{"item_id": item.pk, "quantity": 0}]}],
            },
        )
    assert "entries[0].items[0]" in exc.value.errors


def test_validate_create_entries_weight_bool(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "Shift", "weight": True}]})
    assert "entries[0].weight" in exc.value.errors


def test_validate_create_entries_blank_label(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "   "}]})
    assert "entries[0].label" in exc.value.errors


def test_validate_create_entries_unknown_key(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "Shift", "bogus": 1}]})
    assert "entries[0]" in exc.value.errors


def test_validate_create_entries_too_many(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    entries = [{"label": f"E {i}", "weight": 1} for i in range(26)]
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": entries})
    assert "entries" in exc.value.errors


def test_validate_create_entries_too_many_items(gm_connection, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    items = [{"item_id": item.pk, "quantity": 1} for _ in range(21)]
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "Loot", "items": items}]})
    assert "entries[0].items" in exc.value.errors


def test_validate_create_entries_unknown_item_id(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Bakery",
                "entries": [{"label": "Loot", "items": [{"item_id": 99999, "quantity": 1}]}],
            },
        )
    assert "entries[0].items[0]" in exc.value.errors
    assert "Unknown item id" in exc.value.errors["entries[0].items[0]"]


def test_validate_create_entries_other_club_item_id(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    other_item = Item.objects.create(club=other_club, name="Foreign", value_cp=10)
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Bakery",
                "entries": [
                    {"label": "Loot", "items": [{"item_id": other_item.pk, "quantity": 1}]}
                ],
            },
        )
    assert "entries[0].items[0]" in exc.value.errors


def test_validate_create_entries_retired_item_id(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    retired_item = Item.objects.create(club=club, name="Wand", retired=True, value_cp=10)
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {
                "name": "Bakery",
                "entries": [
                    {"label": "Loot", "items": [{"item_id": retired_item.pk, "quantity": 1}]}
                ],
            },
        )
    assert "entries[0].items[0]" in exc.value.errors


# =============================================================================
# Validation: update
# =============================================================================


def test_validate_update_valid(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery", cost=2)
    cleaned = validate(conn.club, {"name": "bakery", "cost": 5, "description": "New text."})
    assert cleaned["name"] == "bakery"
    assert cleaned["cost"] == 5
    assert cleaned["description"] == "New text."
    assert "start_date" not in cleaned
    assert "end_date" not in cleaned


def test_validate_update_unknown_key(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "bogus": 1})
    assert "bogus" in str(exc.value)


def test_validate_update_blank_name(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "   "})
    assert "name" in exc.value.errors


def test_validate_update_no_field_to_change(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery"})
    assert "at least one" in str(exc.value).lower()


def test_validate_update_action_not_found(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Missing", "cost": 2})
    assert "No downtime action" in str(exc.value)


def test_validate_update_cost_zero(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "cost": 0})
    assert "cost" in exc.value.errors


def test_validate_update_end_before_start_merged(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery", start_date="2026-06-01")
    with pytest.raises(ChangeInvalid) as exc:
        validate(
            conn.club,
            {"name": "Bakery", "start_date": "2026-01-01", "end_date": "2025-12-31"},
        )
    assert "end_date" in exc.value.errors


def test_validate_update_entries_unknown_key(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import validate

    _make_action(club, "Bakery")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "Shift", "bogus": 1}]})
    assert "entries[0]" in exc.value.errors


# =============================================================================
# Validation: retire
# =============================================================================


def test_validate_retire_valid_defaults_today(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_retire import validate

    _make_action(club, "Bakery")
    cleaned = validate(conn.club, {"name": "Bakery"})
    assert cleaned["end_date"] == _today().isoformat()


def test_validate_retire_with_end_date(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_retire import validate

    _make_action(club, "Bakery")
    cleaned = validate(conn.club, {"name": "Bakery", "end_date": "2026-03-01"})
    assert cleaned["end_date"] == "2026-03-01"


def test_validate_retire_end_before_start(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_retire import validate

    _make_action(club, "Bakery", start_date="2026-06-01")
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "end_date": "2026-01-01"})
    assert "end_date" in exc.value.errors


def test_validate_retire_action_not_found(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_retire import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Missing"})
    assert "No downtime action" in str(exc.value)


# =============================================================================
# Services: propose leaves everything unchanged until approval
# =============================================================================


def test_propose_create_creates_no_row(gm_connection, club):
    conn, _ = gm_connection
    before = DowntimeAction.objects.for_club(club).count()
    _propose(conn, CREATE_KIND, {"name": "Bakery", "cost": 2})
    assert DowntimeAction.objects.for_club(club).count() == before


def test_approve_create_makes_action(club_admin, gm_connection, club):
    conn, _ = gm_connection
    change, _ = _propose(conn, CREATE_KIND, {"name": "Bakery", "description": "Fresh.", "cost": 3})
    change = approve(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.APPROVED
    assert change.approved_by == club_admin
    action = change.target
    assert isinstance(action, DowntimeAction)
    assert action.club == conn.club
    assert action.name == "Bakery"
    assert action.description == "Fresh."
    assert action.cost == 3
    assert change.applied == {
        "name": "Bakery",
        "building": "inn",
        "description": "Fresh.",
        "cost": 3,
        "start_date": None,
        "end_date": None,
        "entries": [],
    }


def test_approve_create_with_entries(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Bakery",
            "cost": 2,
            "entries": [
                {"label": "Shift", "weight": 1, "coins": 5},
                {"label": "Loot", "weight": 3, "items": [{"item_id": item.pk, "quantity": 2}]},
            ],
        },
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    assert change.status == ProposedChange.Status.APPROVED
    action = change.target
    assert action.name == "Bakery"
    assert change.applied["entries"] == [
        {"label": "Shift", "weight": 1, "coins": 5, "items": []},
        {"label": "Loot", "weight": 3, "coins": 0, "items": [{"item_id": item.pk, "quantity": 2}]},
    ]
    db_entries = list(action.entries.order_by("order", "id"))
    assert [e.label for e in db_entries] == ["Shift", "Loot"]
    assert [e.order for e in db_entries] == [0, 1]
    assert db_entries[0].items.count() == 0
    assert db_entries[1].items.count() == 1
    entry_item = db_entries[1].items.get()
    assert entry_item.item_id == item.pk
    assert entry_item.quantity == 2


def test_approve_create_refuses_retired_item_at_approve(club_admin, gm_connection, club):
    conn, _ = gm_connection
    item = Item.objects.create(club=club, name="Wand", value_cp=10)  # active when proposed
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Bakery",
            "entries": [{"label": "Loot", "items": [{"item_id": item.pk, "quantity": 1}]}],
        },
    )
    # The item is retired between propose and approve.
    item.retired = True
    item.save()

    with pytest.raises(ChangeInvalid, match="Unknown item id"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


def test_reject_create_creates_no_action(club_admin, gm_connection, club):
    conn, _ = gm_connection
    _propose(conn, CREATE_KIND, {"name": "Bakery"})
    change = ProposedChange.objects.get()
    change = reject(change, club_admin)
    assert change.status == ProposedChange.Status.REJECTED
    assert not DowntimeAction.objects.for_club(club).exists()


def test_approve_create_stale_refuses(club_admin, gm_connection, club):
    """Editing the action between propose and approve refuses; stays pending."""
    conn, _ = gm_connection
    change, _ = _propose(conn, CREATE_KIND, {"name": "Bakery", "cost": 1})
    action = _make_action(club, "Bakery")  # someone else created it with the same name
    action.cost = 99
    action.save()

    with pytest.raises(ChangeInvalid, match="already exists"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert DowntimeAction.objects.for_club(club).filter(name="Bakery").count() == 1


def test_undo_create_deletes_untouched_action(club_admin, gm_connection, club):
    conn, _ = gm_connection
    change, _ = _propose(conn, CREATE_KIND, {"name": "Bakery", "cost": 2})
    change = approve(change, club_admin)
    action_pk = change.target_id

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not DowntimeAction.objects.filter(pk=action_pk).exists()


def test_undo_create_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    change, _ = _propose(conn, CREATE_KIND, {"name": "Bakery", "cost": 2})
    change = approve(change, club_admin)
    action = change.target
    action.description = "Edited after approval."
    action.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_create_refuses_entries(club_admin, gm_connection, club, character):
    conn, _ = gm_connection
    change, _ = _propose(conn, CREATE_KIND, {"name": "Bakery", "cost": 2})
    change = approve(change, club_admin)
    action = change.target
    DowntimeEntry.objects.create(action=action, label="Shift", weight=1)

    with pytest.raises(ChangeNotUndoable, match="entries were changed after it was created"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_create_removes_entries(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Bakery",
            "cost": 2,
            "entries": [
                {
                    "label": "Shift",
                    "weight": 1,
                    "coins": 5,
                    "items": [{"item_id": item.pk, "quantity": 2}],
                }
            ],
        },
    )
    change = approve(change, club_admin)
    action_pk = change.target_id

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    assert not DowntimeAction.objects.filter(pk=action_pk).exists()
    assert not DowntimeEntry.objects.filter(action_id=action_pk).exists()


def test_undo_create_refuses_used(club_admin, gm_connection, club, character):
    conn, _ = gm_connection
    change, _ = _propose(conn, CREATE_KIND, {"name": "Bakery", "cost": 2})
    change = approve(change, club_admin)
    action = change.target
    DowntimeResult.objects.create(character=character, action=action)

    with pytest.raises(ChangeNotUndoable, match="used since"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Services: update
# =============================================================================


def test_approve_update_changes_fields(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2, description="Old.")
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "cost": 5})
    change = approve(change, club_admin)
    change.refresh_from_db()

    action.refresh_from_db()
    assert action.cost == 5
    assert action.description == "Old."
    assert change.applied["cost"] == 5
    assert change.target_id == action.pk


def test_approve_update_replaces_entries(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    DowntimeEntry.objects.create(action=action, label="Old", weight=1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {
            "name": "Bakery",
            "entries": [
                {"label": "New", "weight": 2, "items": [{"item_id": item.pk, "quantity": 3}]}
            ],
        },
    )
    change = approve(change, club_admin)
    change.refresh_from_db()

    action.refresh_from_db()
    assert list(action.entries.values_list("label", flat=True)) == ["New"]
    entry = action.entries.get()
    entry_item = entry.items.get()
    assert entry_item.item_id == item.pk
    assert entry_item.quantity == 3
    assert change.applied["entries"] == [
        {"label": "New", "weight": 2, "coins": 0, "items": [{"item_id": item.pk, "quantity": 3}]}
    ]


def test_approve_update_entries_clears(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    DowntimeEntry.objects.create(action=action, label="Old", weight=1)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "entries": []})
    change = approve(change, club_admin)
    change.refresh_from_db()

    action.refresh_from_db()
    assert action.entries.count() == 0
    assert change.applied["entries"] == []


def test_approve_update_entries_absent_leaves_unchanged(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    DowntimeEntry.objects.create(action=action, label="Old", weight=1)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "cost": 5})
    change = approve(change, club_admin)
    change.refresh_from_db()

    action.refresh_from_db()
    assert action.entries.count() == 1
    assert action.entries.get().label == "Old"
    assert change.applied["entries"] == [{"label": "Old", "weight": 1, "coins": 0, "items": []}]


def test_approve_update_stale_entries_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Bakery", "entries": [{"label": "New", "weight": 1}]},
    )
    # The entries are edited after the proposal.
    DowntimeEntry.objects.create(action=action, label="Changed", weight=1)

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


def test_approve_update_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "cost": 5})
    # The action is edited after the proposal.
    action.cost = 99
    action.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    action.refresh_from_db()
    assert action.cost == 99


def test_undo_update_restores_snapshot(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2, description="Old.")
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "cost": 5, "description": "New."})
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    action.refresh_from_db()
    assert action.cost == 2
    assert action.description == "Old."


def test_undo_update_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "cost": 5})
    change = approve(change, club_admin)
    action.cost = 7
    action.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    action.refresh_from_db()
    assert action.cost == 7


def test_undo_update_restores_entries(club_admin, gm_connection, club, item):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    DowntimeEntry.objects.create(action=action, label="Old", weight=1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Bakery", "entries": [{"label": "New", "weight": 2}]},
    )
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    action.refresh_from_db()
    assert list(action.entries.values_list("label", flat=True)) == ["Old"]


def test_undo_update_refuses_entries_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    change, _ = _propose(conn, UPDATE_KIND, {"name": "Bakery", "cost": 5})
    change = approve(change, club_admin)
    action.entries.create(label="Added later", weight=1)

    with pytest.raises(ChangeNotUndoable, match="entries were changed after it was updated"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_update_refuses_used(club_admin, gm_connection, club, character, item):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", cost=2)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": "Bakery", "entries": [{"label": "Shift", "weight": 1}]},
    )
    change = approve(change, club_admin)
    # A result pointing at a current entry means the action was used.
    entry = action.entries.get()
    DowntimeResult.objects.create(character=character, action=action, entry=entry)

    with pytest.raises(ChangeNotUndoable, match="used since"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Services: retire
# =============================================================================


def test_approve_retire_sets_end_date_never_deletes(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Bakery", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    change.refresh_from_db()

    action.refresh_from_db()
    assert action.end_date == date(2026, 1, 1)
    assert DowntimeAction.objects.filter(pk=action.pk).exists()  # never deleted
    assert change.applied == {"end_date": "2026-01-01"}


def test_approve_retire_defaults_end_date_today(club_admin, gm_connection, club):
    conn, _ = gm_connection
    _make_action(club, "Bakery")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Bakery"})
    change = approve(change, club_admin)
    action = change.target
    action.refresh_from_db()
    assert action.end_date == _today()


def test_approve_retire_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Bakery", "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    action.end_date = date(2026, 2, 1)
    action.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    action.refresh_from_db()
    assert action.end_date == date(2026, 2, 1)


def test_undo_retire_restores_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", end_date=date(2026, 3, 1))
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Bakery", "end_date": "2026-01-01"})
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    action.refresh_from_db()
    assert action.end_date == date(2026, 3, 1)


def test_undo_retire_refuses_edited(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Bakery", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    action.end_date = date(2026, 5, 1)
    action.save()

    with pytest.raises(ChangeNotUndoable, match="edited after it was retired"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_retire_refuses_entries(club_admin, gm_connection, club, character):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, RETIRE_KIND, {"name": "Bakery", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    DowntimeEntry.objects.create(action=action, label="Shift", weight=1)

    with pytest.raises(ChangeNotUndoable, match="has entries"):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Undo guards
# =============================================================================


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_undo_not_approved(club_admin, gm_connection, make_change, status):
    conn, _ = gm_connection
    change = make_change(
        connection=conn,
        kind=UPDATE_KIND,
        payload={"name": "Bakery", "cost": 2},
        before={"name": "Bakery", "cost": 1},
        applied={"name": "Bakery", "cost": 2},
        status=status,
    )
    with pytest.raises(ChangeNotApplicable):
        undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == status


# =============================================================================
# Scoping
# =============================================================================


def test_find_action_other_club_not_visible(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import find_action

    _make_action(other_club, "Bakery")
    assert find_action(conn.club, "Bakery") is None


def test_create_other_club_no_clash(gm_connection, club, other_club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    _make_action(other_club, "Bakery")  # active in other club
    cleaned = validate(conn.club, {"name": "Bakery"})
    assert cleaned["name"] == "Bakery"


# =============================================================================
# Diff rows
# =============================================================================


def test_diff_create_shows_before_dash(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={"name": "Bakery", "cost": 2},
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Name"].before == "—"
    assert rows["Name"].after == "Bakery"
    assert rows["Cost (points)"].after == "2"
    assert rows["Start date"].after == "—"


def test_diff_update_shows_before_and_after(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={"name": "Bakery", "cost": 5},
        before={
            "name": "Bakery",
            "cost": 2,
            "description": "",
            "start_date": None,
            "end_date": None,
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Cost (points)"].before == "2"
    assert rows["Cost (points)"].after == "5"
    assert rows["Description"].before == "—"
    assert rows["Description"].after == "—"


def test_diff_create_entry_rows(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={
            "name": "Bakery",
            "entries": [
                {"label": "Shift", "weight": 1, "coins": 5},
                {"label": "Loot", "weight": 3, "items": [{"item_id": item.pk, "quantity": 2}]},
            ],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Reward 1"].before == "—"
    assert rows["Reward 1"].after == "Shift - 25.0% - 5 cp"
    assert rows["Reward 2"].before == "—"
    assert rows["Reward 2"].after == f"Loot - 75.0% - 2 x {item.name}"


def test_diff_create_chances_match_services(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={
            "name": "Bakery",
            "entries": [
                {"label": "A", "weight": 1},
                {"label": "B", "weight": 3},
            ],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    # weights 1 and 3 out of a total of 4 -> 25.0% and 75.0%
    assert rows["Reward 1"].after == "A - 25.0%"
    assert rows["Reward 2"].after == "B - 75.0%"


def test_diff_create_empty_table_warning(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=CREATE_KIND,
        payload={"name": "Bakery", "entries": []},
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Rewards"].before == "—"
    assert (
        rows["Rewards"].after
        == "None yet. Players cannot spend on this action until it has rewards."
    )


def test_diff_update_replaces_table(gm_connection, club, item):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={
            "name": "Bakery",
            "entries": [
                {"label": "New", "weight": 2, "items": [{"item_id": item.pk, "quantity": 1}]}
            ],
        },
        before={
            "name": "Bakery",
            "cost": 1,
            "description": "",
            "start_date": None,
            "end_date": None,
            "entries": [{"label": "Old", "weight": 1, "coins": 0, "items": []}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert rows["Reward 1"].before == "Old - 100.0%"
    assert rows["Reward 1"].after == f"New - 100.0% - 1 x {item.name}"


def test_diff_update_entries_absent_shows_no_rows(gm_connection, club):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_update import diff

    change = ProposedChange(
        club=conn.club,
        connection=conn,
        kind=UPDATE_KIND,
        payload={"name": "Bakery", "cost": 5},
        before={
            "name": "Bakery",
            "cost": 2,
            "description": "",
            "start_date": None,
            "end_date": None,
            "entries": [{"label": "Old", "weight": 1, "coins": 0, "items": []}],
        },
        status=ProposedChange.Status.PENDING,
    )
    rows = {r.label: r for r in diff(change)}
    assert "Reward 1" not in rows


# =============================================================================
# MCP: read tools
# =============================================================================


def test_list_downtime_actions_only_this_club(
    call, gm_connection, other_club_gm_connection, club, other_club
):
    _make_action(club, "Bakery")
    _make_action(club, "Tavern")
    _make_action(other_club, "Other Club Action")
    _, res = call(gm_connection[1], "list_downtime_actions")
    assert [a["name"] for a in res["structuredContent"]["actions"]] == ["Bakery", "Tavern"]
    _, res = call(other_club_gm_connection[1], "list_downtime_actions")
    assert [a["name"] for a in res["structuredContent"]["actions"]] == ["Other Club Action"]


def test_list_downtime_actions_status(call, gm_connection, club):
    _make_action(club, "Upcoming", start_date=_today() + timedelta(days=2))
    _make_action(club, "Ended", end_date=_today() - timedelta(days=1))
    _make_action(club, "Live")
    _, res = call(gm_connection[1], "list_downtime_actions")
    statuses = {a["name"]: a["status"] for a in res["structuredContent"]["actions"]}
    assert statuses["Upcoming"] == "upcoming"
    assert statuses["Ended"] == "ended"
    assert statuses["Live"] == "live"


def test_get_downtime_action_in_club(call, gm_connection, club):
    action = _make_action(club, "Bakery", cost=4)
    _, res = call(gm_connection[1], "get_downtime_action", action_id=action.pk)
    data = res["structuredContent"]
    assert data["action_id"] == action.pk
    assert data["name"] == "Bakery"
    assert data["cost"] == 4
    assert data["status"] == "live"


def test_get_downtime_action_other_club_error(call, gm_connection, other_club):
    action = _make_action(other_club, "Other")
    err, res = call(gm_connection[1], "get_downtime_action", action_id=action.pk)
    assert (
        err and f"No downtime action with id {action.pk} in this club." in res["content"][0]["text"]
    )


def test_get_downtime_action_unknown_error(call, gm_connection):
    err, res = call(gm_connection[1], "get_downtime_action", action_id=9999)
    assert err and "No downtime action with id 9999 in this club." in res["content"][0]["text"]


# =============================================================================
# MCP: propose create
# =============================================================================


def test_mcp_propose_create_ok(call, gm_connection, club):
    conn, secret = gm_connection
    before = DowntimeAction.objects.for_club(club).count()
    err, res = call(
        secret,
        "propose_downtime_action",
        name="Bakery",
        description="Fresh.",
        cost=2,
        note="please",
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["kind"] == CREATE_KIND
    assert data["status"] == "pending"
    assert data["payload"]["name"] == "Bakery"
    assert data["payload"]["cost"] == 2
    assert data["proposed_change_id"] == ProposedChange.objects.get().pk
    assert DowntimeAction.objects.for_club(club).count() == before  # no row yet


def test_mcp_propose_create_defaults(call, gm_connection):
    _, secret = gm_connection
    _, res = call(secret, "propose_downtime_action", name="Minimal")
    p = res["structuredContent"]["payload"]
    assert p["name"] == "Minimal"
    assert p["description"] == ""
    assert p["cost"] == 1
    assert p["start_date"] is None
    assert p["end_date"] is None
    assert p["entries"] == []


def test_mcp_propose_create_with_entries(call, gm_connection, club, item):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_downtime_action",
        name="Bakery",
        entries=[
            {"label": "Shift", "weight": 2, "coins": 5},
            {"label": "Loot", "weight": 1, "items": [{"item_id": item.pk, "quantity": 2}]},
        ],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert data["payload"]["entries"] == [
        {"label": "Shift", "weight": 2, "coins": 5, "coins_formatted": "5 cp", "items": []},
        {
            "label": "Loot",
            "weight": 1,
            "coins": 0,
            "coins_formatted": "0 cp",
            "items": [{"item_id": item.pk, "quantity": 2}],
        },
    ]
    assert DowntimeAction.objects.for_club(club).count() == 0  # no row yet


def test_mcp_propose_create_bad_item_id(call, gm_connection):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_downtime_action",
        name="Bakery",
        entries=[{"label": "Loot", "items": [{"item_id": 99999, "quantity": 1}]}],
    )
    assert err
    assert "Unknown item id" in res["content"][0]["text"]
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_name_clash(call, gm_connection, club):
    _make_action(club, "Active Bakery")
    _, secret = gm_connection
    err, res = call(secret, "propose_downtime_action", name="ACTIVE BAKERY")
    assert err
    assert "already exists" in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_validation_errors(call, gm_connection):
    _, secret = gm_connection
    for args, expected in (
        ({"name": "  "}, "name is required"),
        ({"name": "x" * 201}, "name must be at most 200"),
        ({"name": "a", "description": "x" * 5001}, "description must be at most 5000"),
        ({"name": "a", "cost": 0}, "cost"),
        ({"name": "a", "start_date": "2026-12-31", "end_date": "2026-01-01"}, "end date"),
    ):
        err, res = call(secret, "propose_downtime_action", **args)
        assert err, args
        assert expected.lower() in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_idempotency(call, gm_connection):
    _, secret = gm_connection
    _, a = call(secret, "propose_downtime_action", name="Bakery", idempotency_key="abc123")
    _, b = call(secret, "propose_downtime_action", name="Bakery", idempotency_key="abc123")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_repeat_pending_name(call, gm_connection):
    _, secret = gm_connection
    _, a = call(secret, "propose_downtime_action", name="Bakery")
    _, b = call(secret, "propose_downtime_action", name="BAKERY", description="diff")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_limit_20(call, gm_connection):
    _, secret = gm_connection
    for i in range(20):
        _, res = call(secret, "propose_downtime_action", name=f"Bakery {i}")
        assert res["structuredContent"]["created"] is True
    err, res = call(secret, "propose_downtime_action", name="Bakery 21")
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


# =============================================================================
# MCP: propose update
# =============================================================================


def test_mcp_propose_update_ok(call, gm_connection, club):
    conn, secret = gm_connection
    _make_action(club, "Bakery", cost=2)
    err, res = call(secret, "propose_downtime_action_update", name="Bakery", cost=5)
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == UPDATE_KIND
    assert DowntimeAction.objects.get(name="Bakery").cost == 2  # unchanged until approval


def test_mcp_propose_update_no_field(call, gm_connection, club):
    _make_action(club, "Bakery")
    _, secret = gm_connection
    err, res = call(secret, "propose_downtime_action_update", name="Bakery")
    assert err
    assert "at least one" in res["content"][0]["text"].lower()


def test_mcp_propose_update_unknown_action(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "propose_downtime_action_update", name="Missing", cost=2)
    assert err and "No downtime action" in res["content"][0]["text"]


# =============================================================================
# MCP: propose retire
# =============================================================================


def test_mcp_propose_retire_ok(call, gm_connection, club):
    conn, secret = gm_connection
    _make_action(club, "Bakery")
    err, res = call(secret, "propose_downtime_action_retire", name="Bakery")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == RETIRE_KIND
    assert res["structuredContent"]["payload"]["end_date"] == _today().isoformat()
    assert DowntimeAction.objects.get(name="Bakery").end_date is None  # unchanged until approval


# =============================================================================
# MCP: tool registration
# =============================================================================


def test_mcp_tools_list_includes_downtime_tools(mcp_raw, gm_connection):
    _, secret = gm_connection
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(secret, body).json()["result"]
    tool_names = [t["name"] for t in result["tools"]]
    for tool in (
        "list_downtime_actions",
        "get_downtime_action",
        "propose_downtime_action",
        "propose_downtime_action_update",
        "propose_downtime_action_retire",
    ):
        assert tool in tool_names
    propose = next(t for t in result["tools"] if t["name"] == "propose_downtime_action")
    props = propose.get("inputSchema", {}).get("properties", {})
    assert "ctx" not in props
    assert "mcp_ctx" not in props


# =============================================================================
# Flavour lines on reward entries
# =============================================================================


@pytest.mark.story("A91")
def test_validate_entries_flavour_kept_stripped_and_blank_omitted(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    cleaned = validate(
        conn.club,
        {
            "name": "Bakery",
            "entries": [
                {"label": "Shift", "flavour": "  The dough rises.  "},
                {"label": "Idle", "flavour": "   "},
                {"label": "None", "flavour": None},
            ],
        },
    )
    assert cleaned["entries"][0]["flavour"] == "The dough rises."
    assert "flavour" not in cleaned["entries"][1]
    assert "flavour" not in cleaned["entries"][2]


@pytest.mark.story("A91")
@pytest.mark.parametrize("bad", ["x" * 201, 5, ["a"]])
def test_validate_entries_flavour_refused(gm_connection, bad):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, {"name": "Bakery", "entries": [{"label": "A", "flavour": bad}]})
    assert "entries[0].flavour" in exc.value.errors


@pytest.mark.story("A91")
def test_validate_entries_flavour_200_allowed(gm_connection):
    conn, _ = gm_connection
    from agent_access.change_kinds.downtime_action_create import validate

    cleaned = validate(
        conn.club, {"name": "Bakery", "entries": [{"label": "A", "flavour": "x" * 200}]}
    )
    assert len(cleaned["entries"][0]["flavour"]) == 200


@pytest.mark.story("A91")
def test_approve_create_saves_flavour(club_admin, gm_connection):
    conn, _ = gm_connection
    change, _ = _propose(
        conn,
        CREATE_KIND,
        {
            "name": "Bakery",
            "entries": [{"label": "A", "flavour": "Warm bread."}, {"label": "B"}],
        },
    )
    change = approve(change, club_admin)
    rows = list(change.target.entries.order_by("order", "id"))
    assert [r.flavour for r in rows] == ["Warm bread.", ""]


@pytest.mark.story("A91")
def test_update_flavour_diff_approve_and_undo(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club)
    DowntimeEntry.objects.create(action=action, label="A", weight=1, flavour="Old line.")
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": action.name, "entries": [{"label": "A", "flavour": "New line."}]},
    )
    from agent_access.change_kinds.downtime_action_update import diff

    assert any("New line." in str(r.after) for r in diff(change))
    change = approve(change, club_admin)
    assert action.entries.get().flavour == "New line."
    undo(change, club_admin)
    assert action.entries.get().flavour == "Old line."


@pytest.mark.story("A91")
def test_update_legacy_snapshot_without_flavour_still_approves(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club)
    DowntimeEntry.objects.create(action=action, label="A", weight=1)
    change, _ = _propose(
        conn,
        UPDATE_KIND,
        {"name": action.name, "entries": [{"label": "A", "flavour": "Hi."}]},
    )
    assert "flavour" not in change.before["entries"][0]
    change = approve(change, club_admin)
    assert action.entries.get().flavour == "Hi."
    undo(change, club_admin)
    assert action.entries.get().flavour == ""


@pytest.mark.story("A91")
def test_get_downtime_action_returns_flavour(call, gm_connection, club):
    action = _make_action(club)
    DowntimeEntry.objects.create(action=action, label="A", weight=1, flavour="Crumbs.")
    DowntimeEntry.objects.create(action=action, label="B", weight=1)
    _, res = call(gm_connection[1], "get_downtime_action", action_id=action.pk)
    assert [e["flavour"] for e in res["structuredContent"]["entries"]] == ["Crumbs.", ""]
