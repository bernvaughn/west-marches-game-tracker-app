"""Tests for leaves_behind in the MCP item proposals (propose_item / update / bundle)."""

import pytest

from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from items.models import Item

pytestmark = [pytest.mark.django_db]


def _get_change():
    return ProposedChange.objects.latest("id")


def test_propose_item_sets_leaves_behind(call, gm_connection, club, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_item",
        name="Healing potion",
        value_cp=5000,
        leaves_behind_item_id=vial.pk,
        leaves_behind_qty=2,
    )
    assert not err, res
    change = _get_change()
    assert change.kind == "item_create"
    assert change.payload["leaves_behind_item_id"] == vial.pk
    assert change.payload["leaves_behind_qty"] == 2
    approve(change, club_admin)
    potion = Item.objects.get(name="Healing potion")
    assert potion.leaves_behind_id == vial.pk
    assert potion.leaves_behind_qty == 2


def test_propose_item_update_set_and_clear(call, gm_connection, club, club_admin, item):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    _, secret = gm_connection
    err, _ = call(
        secret,
        "propose_item_update",
        name=item.name,
        leaves_behind_item_id=vial.pk,
        leaves_behind_qty=3,
    )
    assert not err
    change = _get_change()
    approve(change, club_admin)
    item.refresh_from_db()
    assert item.leaves_behind_id == vial.pk
    assert item.leaves_behind_qty == 3

    # Blank string clears the link.
    err, _ = call(secret, "propose_item_update", name=item.name, leaves_behind_item_id="")
    assert not err
    change = _get_change()
    approve(change, club_admin)
    item.refresh_from_db()
    assert item.leaves_behind_id is None


def test_propose_item_update_undo_restores(call, gm_connection, club, club_admin, item):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    _, secret = gm_connection
    err, _ = call(
        secret,
        "propose_item_update",
        name=item.name,
        leaves_behind_item_id=vial.pk,
        leaves_behind_qty=4,
    )
    assert not err
    change = approve(_get_change(), club_admin)
    item.refresh_from_db()
    assert item.leaves_behind_id == vial.pk
    undo(change, club_admin)
    item.refresh_from_db()
    assert item.leaves_behind_id is None
    assert item.leaves_behind_qty == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"leaves_behind_qty": 0},
        {"leaves_behind_qty": 100},
        {"leaves_behind_qty": True},
        {"leaves_behind_item_id": "abc"},
    ],
)
def test_propose_item_refuses_bad_values(call, gm_connection, kwargs):
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="Potion", **kwargs)
    assert err
    assert not ProposedChange.objects.exists()


def test_propose_item_refuses_foreign_and_retired(call, gm_connection, club, other_club):
    foreign = Item.objects.create(club=other_club, name="Foreign vial", value_cp=5)
    retired = Item.objects.create(club=club, name="Old vial", value_cp=5, retired=True)
    _, secret = gm_connection
    err, _ = call(secret, "propose_item", name="Potion", leaves_behind_item_id=foreign.pk)
    assert err
    err, _ = call(secret, "propose_item", name="Potion", leaves_behind_item_id=retired.pk)
    assert err
    assert not ProposedChange.objects.exists()


def test_propose_item_update_refuses_self_and_loop(call, gm_connection, club, item):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    item.leaves_behind = vial
    item.save()
    _, secret = gm_connection
    # Self-reference refused.
    err, _ = call(secret, "propose_item_update", name=item.name, leaves_behind_item_id=item.pk)
    assert err
    # Loop: vial -> item while item -> vial.
    err, _ = call(
        secret, "propose_item_update", name="Empty vial", leaves_behind_item_id=item.pk
    )
    assert err
    assert ProposedChange.objects.count() == 0


def test_diff_shows_leaves_behind_name(call, gm_connection, club, item):
    from agent_access.change_kinds import get as get_kind

    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    _, secret = gm_connection
    err, _ = call(
        secret, "propose_item_update", name=item.name, leaves_behind_item_id=vial.pk
    )
    assert not err
    change = _get_change()
    rows = get_kind("item_update").diff(change)
    row = next(r for r in rows if r.label == "Leaves behind (item id)")
    assert row.after == "Empty vial"
    assert row.before == "—"


def test_describe_mcp_has_leaves_behind_rule(gm_connection):
    from asgiref.sync import async_to_sync

    from agent_access.mcp.server import server
    from agent_access.mcp.tools_describe import describe_mcp

    class _Ctx:
        def __init__(self, connection):
            self.connection = connection
            self.club = connection.club
            self.user = connection.user

    conn, _ = gm_connection
    result = describe_mcp(_Ctx(conn))
    rule = result["leaves_behind_rule"]
    assert "leaves_behind_item_id" in rule
    assert "loop" in rule
    # Tool signatures expose the new fields.
    tools = {t.name: t for t in async_to_sync(server.list_tools)()}
    props = set(tools["propose_item"].input_schema["properties"])
    assert {"leaves_behind_item_id", "leaves_behind_qty"} <= props
    props = set(tools["propose_item_update"].input_schema["properties"])
    assert {"leaves_behind_item_id", "leaves_behind_qty"} <= props


def test_get_item_returns_leaves_behind(call, gm_connection, club):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = Item.objects.create(
        club=club, name="Potion", value_cp=50, leaves_behind=vial, leaves_behind_qty=2
    )
    _, secret = gm_connection
    err, res = call(secret, "get_item", item_id=potion.pk)
    assert not err
    data = res["structuredContent"]
    assert data["leaves_behind_item_id"] == vial.pk
    assert data["leaves_behind_name"] == "Empty vial"
    assert data["leaves_behind_qty"] == 2


def test_bundle_leaves_behind_ref(call, gm_connection, club, club_admin):
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_bundle",
        name="Potion kit",
        items=[
            {"temp_id": "$vial", "name": "Empty vial", "value_cp": 5},
            {
                "temp_id": "$potion",
                "name": "Healing potion",
                "value_cp": 5000,
                "leaves_behind_ref": "$vial",
                "leaves_behind_qty": 1,
            },
        ],
    )
    assert not err, res
    change = ProposedChange.objects.filter(kind="bundle").latest("id")
    approve(change, club_admin)
    potion = Item.objects.get(name="Healing potion")
    vial = Item.objects.get(name="Empty vial")
    assert potion.leaves_behind_id == vial.pk
    assert potion.leaves_behind_qty == 1
