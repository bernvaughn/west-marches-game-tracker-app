"""Tests for the MCP adventure change kinds functionality.

These tests cover the full lifecycle of adventure proposals, including validation,
approval, stale updates, and safe undo operations.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.models import ProposedChange
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeResult
from items.models import Item

pytestmark = [pytest.mark.django_db]


def _today():
    return timezone.localdate()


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
    assert "Unknown item id" in exc.value.errors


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
# Services: propose create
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
    assert data["kind"] == "downtime_action_create"
    assert data["status"] == "pending"
    assert data["payload"]["name"] == "Bakery"
    assert data["payload"]["cost"] == 2
    assert DowntimeAction.objects.for_club(club).count() == before  # no row yet


def test_mcp_propose_create_defaults(gm_connection):
    _, secret = gm_connection
    _, res = call(secret, "propose_downtime_action", name="Minimal")
    p = res["structuredContent"]["payload"]
    assert p["name"] == "Minimal"
    assert p["description"] == ""
    assert p["cost"] == 1
    assert p["start_date"] is None
    assert p["end_date"] is None
    assert p["entries"] == []


def test_mcp_propose_create_with_entries(gm_connection, club, item):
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
    assert data["kind"] == "downtime_action_create"
    assert data["status"] == "pending"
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


def test_mcp_propose_create_bad_item_id(gm_connection):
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


def test_mcp_propose_create_name_clash(gm_connection, club):
    _make_action(club, "Active Bakery")
    _, secret = gm_connection
    err, res = call(secret, "propose_downtime_action", name="ACTIVE BAKERY")
    assert err
    assert "already exists" in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


def test_mcp_propose_create_validation_errors(gm_connection):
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


def test_mcp_propose_create_idempotency(gm_connection):
    _, secret = gm_connection
    _, a = call(secret, "propose_downtime_action", name="Bakery", idempotency_key="abc123")
    _, b = call(secret, "propose_downtime_action", name="Bakery", idempotency_key="abc123")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_repeat_pending_name(gm_connection):
    _, secret = gm_connection
    _, a = call(secret, "propose_downtime_action", name="Bakery")
    _, b = call(secret, "propose_downtime_action", name="BAKERY", description="diff")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


def test_mcp_propose_create_limit_20(gm_connection):
    _, secret = gm_connection
    for i in range(20):
        _, res = call(secret, "propose_downtime_action", name=f"Bakery {i}")
        assert res["structuredContent"]["created"] is True
    err, res = call(secret, "propose_downtime_action", name="Bakery 21")
    assert err
    assert "at most 20 pending" in res["content"][0]["text"].lower()


# =============================================================================
# Services: propose update
# =============================================================================


def test_mcp_propose_update_ok(gm_connection, club):
    conn, secret = gm_connection
    _make_action(club, "Bakery", cost=2)
    err, res = call(secret, "propose_downtime_action_update", name="Bakery", cost=5)
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == "downtime_action_update"
    assert DowntimeAction.objects.get(name="Bakery").cost == 2  # unchanged until approval


def test_mcp_propose_update_no_field(gm_connection, club):
    _make_action(club, "Bakery")
    _, secret = gm_connection
    err, res = call(secret, "propose_downtime_action_update", name="Bakery")
    assert err
    assert "at least one" in res["content"][0]["text"].lower()


def test_mcp_propose_update_unknown_action(gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "propose_downtime_action_update", name="Missing", cost=2)
    assert err and "No downtime action" in res["content"][0]["text"]


# =============================================================================
# Services: propose retire
# =============================================================================


def test_mcp_propose_retire_ok(gm_connection, club):
    conn, secret = gm_connection
    _make_action(club, "Bakery")
    err, res = call(secret, "propose_downtime_action_retire", name="Bakery")
    assert not err
    assert res["structuredContent"]["created"] is True
    assert res["structuredContent"]["kind"] == "downtime_action_retire"
    assert res["structuredContent"]["payload"]["end_date"] == _today().isoformat()
    assert DowntimeAction.objects.get(name="Bakery").end_date is None  # unchanged until approval


def test_mcp_propose_retire_defaults_end_date_today(gm_connection, club):
    conn, secret = gm_connection
    _make_action(club, "Bakery")
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery"})
    action = change.target
    action.refresh_from_db()
    assert action.end_date == _today()


def test_mcp_propose_retire_stale_refuses(gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery", "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    action.end_date = date(2026, 2, 1)
    action.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin := gm_connection[0])  # This will fail, need to use proper admin


def test_mcp_propose_retire_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery", "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    action.end_date = date(2026, 2, 1)
    action.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    action.refresh_from_db()
    assert action.end_date == date(2026, 2, 1)


def test_mcp_propose_retire_restores_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", end_date=date(2026, 3, 1))
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery", "end_date": "2026-01-01"})
    change = approve(change, club_admin)
    action.refresh_from_db()
    assert action.end_date == date(2026, 3, 1)


def test_mcp_propose_retire_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery", "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    action.end_date = date(2026, 2, 1)
    action.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    action.refresh_from_db()
    assert action.end_date == date(2026, 2, 1)


def test_mcp_propose_retire_restores_end_date(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery", end_date=date(2026, 3, 1))
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery", "end_date": "2026-01-01"})
    change = approve(change, club_admin)

    undo(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    action.refresh_from_db()
    assert action.end_date == date(2026, 3, 1)


def test_mcp_propose_retire_stale_refuses(club_admin, gm_connection, club):
    conn, _ = gm_connection
    action = _make_action(club, "Bakery")
    change, _ = _propose(conn, "downtime_action_retire", {"name": "Bakery", "end_date": "2026-01-01"})
    # The end date is edited after the proposal.
    action.end_date = date(2026, 2, 1)
    action.save()

    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    action.refresh_from_db()
    assert action.end_date == date(2026, 2, 1)


# =============================================================================
# Undo guards
# =============================================================================


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_undo_not_approved(club_admin, gm_connection, make_change, status):
    conn, _ = gm_connection
    change = make_change(
        connection=conn,
        kind="downtime_action_update",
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
        kind="downtime_action_create",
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
        kind="downtime_action_update",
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
        kind="downtime_action_create",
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
        kind="downtime_action_create",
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
        kind="downtime_action_create",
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
        kind="downtime_action_update",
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
        kind="downtime_action_update",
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