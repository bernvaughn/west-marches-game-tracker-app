"""Tests for full item and action detail, and proposal outcomes (A27, A28 agent side)."""

import json

import pytest
from django.utils import timezone

from accounts.models import Membership
from agent_access.change_kinds import all_kinds
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, propose, reject
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeEntryItem
from items.models import ContainerSlot, ContainerSlotOption, Item

pytestmark = [pytest.mark.django_db]


def _today():
    return timezone.localdate()


H = {"HTTP_HOST": "testserver"}


def _make_item(club, **kw):
    defaults = {
        "name": "Test Item",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "value_cp": 100,
        "rarity": "",
        "magic_type": "",
        "weight_hundredth_lb": None,
        "is_container": False,
        "is_stacked": False,
        "unit_name": "",
        "value_units": 1,
        "retired": False,
    }
    defaults.update(kw)
    return Item.objects.create(club=club, **defaults)


def _make_container_with_slots(club, name="Chest", slot_data=None):
    """Create a container item with slots and options.

    slot_data: list of dicts with keys: chance_pct, unknown, options (list of
    dicts with item, qty_min, qty_max, weight)
    """
    container = _make_item(club, name=name, is_container=True)
    if slot_data is None:
        slot_data = [
            {
                "chance_pct": 100,
                "unknown": False,
                "options": [
                    {
                        "item": _make_item(club, name="Gold Coin", value_cp=100),
                        "qty_min": 1,
                        "qty_max": 10,
                        "weight": 1,
                    }
                ],
            }
        ]
    for idx, slot_info in enumerate(slot_data):
        slot = ContainerSlot.objects.create(
            container=container,
            chance_pct=slot_info["chance_pct"],
            unknown=slot_info["unknown"],
            position=idx,
        )
        for opt_info in slot_info["options"]:
            ContainerSlotOption.objects.create(
                slot=slot,
                item=opt_info["item"],
                qty_min=opt_info.get("qty_min", 1),
                qty_max=opt_info.get("qty_max", 1),
                weight=opt_info.get("weight", 1),
            )
    return container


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


def _make_action_with_entries(club, name="Bakery Shift", entries_data=None):
    """Create an action with reward entries.

    entries_data: list of dicts with label, weight, coins, items (list of {item, quantity})
    """
    action = _make_action(club, name=name)
    if entries_data is None:
        item = _make_item(club, name="Bread", value_cp=50)
        entries_data = [
            {
                "label": "Good loaf",
                "weight": 2,
                "coins": 100,
                "items": [{"item": item, "quantity": 1}],
            },
            {"label": "Burnt loaf", "weight": 1, "coins": 0, "items": []},
        ]
    for idx, entry_info in enumerate(entries_data):
        entry = DowntimeEntry.objects.create(
            action=action,
            label=entry_info["label"],
            weight=entry_info["weight"],
            coins=entry_info.get("coins", 0),
            order=idx,
        )
        for item_info in entry_info.get("items", []):
            DowntimeEntryItem.objects.create(
                entry=entry, item=item_info["item"], quantity=item_info.get("quantity", 1)
            )
    return action


def _propose(conn, kind, payload, key=None):
    return propose(conn, kind, dict(payload), idempotency_key=key)


@pytest.fixture
def mcp_raw_client():
    from django.test import Client

    MCP_HEADERS = {
        "HTTP_ACCEPT": "application/json, text/event-stream",
        "HTTP_MCP_PROTOCOL_VERSION": "2025-11-25",
    }

    def call(secret, body, headers=None):
        extra = dict(MCP_HEADERS)
        if secret is not None:
            extra["HTTP_AUTHORIZATION"] = f"Bearer {secret}"
        extra.update(headers or {})
        return Client().post(
            "/mcp", data=json.dumps(body), content_type="application/json", **extra
        )

    return call


@pytest.fixture
def mcp_call(mcp_raw_client):
    def call(secret, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        response = mcp_raw_client(secret, body)
        data = response.json()
        return response.status_code, data.get("result", data)

    return call


def sc(mcp_call, secret, tool, **args):
    status, result = mcp_call(secret, tool, **args)
    assert status == 200 and not result.get("isError"), f"Tool error: {result}"
    return result["structuredContent"]


# =============================================================================
# get_item tests (via MCP - requires GM)
# =============================================================================


def test_get_item_all_fields_present(mcp_call, gm_connection, club):
    item = _make_item(
        club,
        name="Magic Sword",
        symbol="MS",
        description="A glowing blade.",
        traits="magical, sharp",
        details="Forged in dragon fire.",
        gm_details="Cursed: wielder takes 1d6 damage on crit.",
        rarity="rare",
        magic_type="weapon",
        value_cp=50000,
        weight_hundredth_lb=1250,  # 12.50 lb
        is_stacked=False,
    )
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_item", item_id=item.pk)

    expected = {
        "id": item.pk,
        "name": "Magic Sword",
        "symbol": "MS",
        "description": "A glowing blade.",
        "traits": "magical, sharp",
        "details": "Forged in dragon fire.",
        "rarity": "rare",
        "magic_type": "weapon",
        "value_cp": 50000,
        "value": "500 gp",
        "weight_hundredth_lb": 1250,
        "weight_units": 1,
        "weight_lb": "12.50",
        "weight": "12.5 lb",
        "is_container": False,
        "is_stacked": False,
        "no_starting_equipment": False,
        "unit_name": "",
        "value_units": 1,
        "coins_min_cp": None,
        "coins_max_cp": None,
        "coins_round_cp": None,
        "coin_range": "",
        "coins_min": None,
        "coins_max": None,
        "coins_round": None,
        "retired": False,
        "gm_details": "Cursed: wielder takes 1d6 damage on crit.",
    }
    assert data == expected


def test_get_item_weight_lb_null(mcp_call, gm_connection, club):
    item = _make_item(club, name="Weightless", weight_hundredth_lb=None)
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_item", item_id=item.pk)
    assert data["weight_hundredth_lb"] is None
    assert data["weight_lb"] is None


def test_get_item_stacked_shows_unit_and_value_units(mcp_call, gm_connection, club):
    item = _make_item(
        club, name="Arrow", is_stacked=True, unit_name="arrow", value_units=20, value_cp=1000
    )
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_item", item_id=item.pk)
    assert data["is_stacked"] is True
    assert data["unit_name"] == "arrow"
    assert data["value_units"] == 20
    assert data["value_cp"] == 1000
    assert data["value"] == "10 gp"


def test_get_item_container_shows_slots(mcp_call, gm_connection, club):
    inner = _make_item(club, name="Gem", value_cp=1000)
    container = _make_container_with_slots(
        club,
        name="Chest",
        slot_data=[
            {
                "chance_pct": 50,
                "unknown": False,
                "options": [{"item": inner, "qty_min": 1, "qty_max": 3, "weight": 2}],
            },
            {
                "chance_pct": 100,
                "unknown": True,
                "options": [
                    {
                        "item": _make_item(club, name="Trap", value_cp=0),
                        "qty_min": 1,
                        "qty_max": 1,
                        "weight": 1,
                    }
                ],
            },
        ],
    )
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_item", item_id=container.pk)

    assert data["is_container"] is True
    assert len(data["slots"]) == 2
    # Slot 0
    assert data["slots"][0]["chance_pct"] == 50
    assert data["slots"][0]["unknown"] is False
    assert len(data["slots"][0]["options"]) == 1
    opt = data["slots"][0]["options"][0]
    assert opt["item_id"] == inner.pk
    assert opt["item_name"] == "Gem"
    assert opt["qty_min"] == 1
    assert opt["qty_max"] == 3
    assert opt["weight"] == 2
    # Slot 1 (unknown)
    assert data["slots"][1]["chance_pct"] == 100
    assert data["slots"][1]["unknown"] is True
    assert len(data["slots"][1]["options"]) == 1


def test_get_item_retired_readable(mcp_call, gm_connection, club):
    item = _make_item(club, name="Old Relic", retired=True)
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_item", item_id=item.pk)
    assert data["retired"] is True
    assert data["name"] == "Old Relic"


def test_get_item_other_club_raises_error(
    mcp_call, gm_connection, other_club_gm_connection, club, other_club
):
    other_item = _make_item(other_club, name="Foreign Item")
    _, secret = gm_connection
    status, result = mcp_call(secret, "get_item", item_id=other_item.pk)
    assert status == 200
    assert result.get("isError") is True
    assert f"No item with id {other_item.pk} in this club." in result["content"][0]["text"]


def test_get_item_unknown_id_raises_error(mcp_call, gm_connection):
    _, secret = gm_connection
    status, result = mcp_call(secret, "get_item", item_id=99999)
    assert status == 200
    assert result.get("isError") is True
    assert "No item with id 99999 in this club." in result["content"][0]["text"]


# =============================================================================
# GM gating tests (gm_details and unknown slots) - direct tool function calls
# =============================================================================


@pytest.fixture
def player_ctx(club, other_player):
    """A non-GM member AgentContext (bypasses bearer auth)."""
    from agent_access.mcp.server import AgentContext
    from agent_access.tokens import create_token

    member = Membership.objects.get(user=other_player, club=club)
    member.is_game_master = False
    member.is_club_admin = False
    member.save()
    conn = create_token(other_player, club, "Player agent")
    return AgentContext(connection=conn, user=other_player, club=club)


@pytest.fixture
def gm_ctx(gm_connection):
    from agent_access.mcp.server import AgentContext

    conn, _ = gm_connection
    return AgentContext(connection=conn, user=conn.user, club=conn.club)


def test_get_item_gm_details_hidden_from_player(gm_ctx, player_ctx, club):
    from agent_access.mcp.tools_lookup import get_item

    item = _make_item(club, name="Secret Item", gm_details="GM ONLY SECRET")

    # GM sees gm_details
    gm_data = get_item(gm_ctx, item.pk)
    assert "gm_details" in gm_data
    assert gm_data["gm_details"] == "GM ONLY SECRET"

    # Player does NOT see gm_details key at all
    player_data = get_item(player_ctx, item.pk)
    assert "gm_details" not in player_data


def test_get_item_unknown_slots_masked_for_player(gm_ctx, player_ctx, club):
    from agent_access.mcp.tools_lookup import get_item

    inner = _make_item(club, name="Gem", value_cp=1000)
    container = _make_container_with_slots(
        club,
        name="Mystery Chest",
        slot_data=[
            {
                "chance_pct": 100,
                "unknown": True,
                "options": [{"item": inner, "qty_min": 1, "qty_max": 1, "weight": 1}],
            }
        ],
    )

    # GM sees the slot with options
    gm_data = get_item(gm_ctx, container.pk)
    assert gm_data["slots"][0]["unknown"] is True
    assert len(gm_data["slots"][0]["options"]) == 1
    assert gm_data["slots"][0]["options"][0]["item_name"] == "Gem"

    # Player sees masked slot (unknown: true, options: [])
    player_data = get_item(player_ctx, container.pk)
    assert player_data["slots"][0]["chance_pct"] == 100
    assert player_data["slots"][0]["unknown"] is True
    assert player_data["slots"][0]["options"] == []


def test_search_items_gm_details_always_present(gm_ctx, player_ctx, club):
    from agent_access.mcp.tools_lookup import search_items

    _make_item(club, name="Secret Item", gm_details="GM ONLY", description="Public desc")

    gm_results = search_items(gm_ctx)["items"]
    gm_item = next(r for r in gm_results if r["name"] == "Secret Item")
    assert gm_item["gm_details"] == "GM ONLY"

    player_results = search_items(player_ctx)["items"]
    player_item = next(r for r in player_results if r["name"] == "Secret Item")
    assert player_item["gm_details"] == "GM ONLY"


# =============================================================================
# get_downtime_action tests (via MCP - requires GM)
# =============================================================================


def test_get_downtime_action_entries_and_chances(mcp_call, gm_connection, club):
    item = _make_item(club, name="Bread", value_cp=50)
    action = _make_action_with_entries(
        club,
        name="Bakery Shift",
        entries_data=[
            {
                "label": "Good loaf",
                "weight": 2,
                "coins": 100,
                "items": [{"item": item, "quantity": 1}],
            },
            {"label": "Burnt loaf", "weight": 1, "coins": 0, "items": []},
        ],
    )
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_downtime_action", action_id=action.pk)

    assert data["action_id"] == action.pk
    assert data["name"] == "Bakery Shift"
    assert data["cost"] == 1
    assert data["has_rewards"] is True
    assert len(data["entries"]) == 2

    # Check entries
    e1, e2 = data["entries"]
    assert e1["label"] == "Good loaf"
    assert e1["weight"] == 2
    assert e1["chance_pct"] == 66.67  # 2/3 * 100
    assert e1["coins"] == 100
    assert e1["items"] == [{"item_id": item.pk, "item_name": "Bread", "quantity": 1}]

    assert e2["label"] == "Burnt loaf"
    assert e2["weight"] == 1
    assert e2["chance_pct"] == 33.33  # 1/3 * 100
    assert e2["coins"] == 0
    assert e2["items"] == []

    # Sum of chances should be 100
    total_chance = sum(e["chance_pct"] for e in data["entries"])
    assert abs(total_chance - 100.0) < 0.01


def test_get_downtime_action_no_entries_has_rewards_false(mcp_call, gm_connection, club):
    action = _make_action(club, name="Empty Action")
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_downtime_action", action_id=action.pk)

    assert data["has_rewards"] is False
    assert data["entries"] == []


def test_get_downtime_action_other_club_refused(mcp_call, gm_connection, other_club):
    action = _make_action(other_club, name="Foreign Action")
    _, secret = gm_connection
    status, result = mcp_call(secret, "get_downtime_action", action_id=action.pk)
    assert status == 200
    assert result.get("isError") is True
    assert f"No downtime action with id {action.pk} in this club." in result["content"][0]["text"]


def test_get_downtime_action_old_keys_intact(mcp_call, gm_connection, club):
    action = _make_action(
        club, name="Old Keys", cost=3, description="Desc", start_date=_today(), end_date=None
    )
    _, secret = gm_connection
    data = sc(mcp_call, secret, "get_downtime_action", action_id=action.pk)

    assert data["action_id"] == action.pk
    assert data["name"] == "Old Keys"
    assert data["description"] == "Desc"
    assert data["cost"] == 3
    assert data["start_date"] == _today().isoformat()
    assert data["end_date"] is None
    assert data["status"] == "live"


# =============================================================================
# list_proposed_changes tests (via MCP - requires GM)
# =============================================================================


@pytest.fixture
def club_admin_connection(club_admin, club):
    from agent_access.tokens import create_token

    return create_token(club_admin, club, "Admin agent")


def test_list_proposed_changes_rejected_shows_decision_note(
    mcp_call, gm_connection, club_admin_connection, club
):
    _, secret = gm_connection
    change, _ = _propose(gm_connection[0], "shop_create", {"name": "Test Shop", "description": ""})
    change = reject(change, club_admin_connection[0].user)
    change.refresh_from_db()

    data = sc(mcp_call, secret, "list_proposed_changes", status="rejected")
    rows = data["proposed_changes"]
    assert len(rows) == 1
    assert rows[0]["decision_note"] == change.decision_note


def test_list_proposed_changes_edited_shows_edited_payload_and_revision(
    mcp_call, gm_connection, club_admin_connection, club
):
    """Note: editing a proposal is done via the admin UI (A29).
    Here we simulate an edited change."""
    _, secret = gm_connection
    change, _ = _propose(
        gm_connection[0], "shop_create", {"name": "Test Shop", "description": "Original"}
    )
    # Simulate an edit
    change.edited_payload = {"name": "Test Shop", "description": "Edited"}
    change.revision = 1
    change.changed_at = timezone.now()
    change.save()

    data = sc(mcp_call, secret, "list_proposed_changes", status="pending")
    rows = data["proposed_changes"]
    assert len(rows) == 1
    assert rows[0]["edited_payload"] == {"name": "Test Shop", "description": "Edited"}
    assert rows[0]["effective_payload"] == {"name": "Test Shop", "description": "Edited"}
    assert rows[0]["revision"] == 1
    assert rows[0]["changed_at"] is not None


def test_list_proposed_changes_approved_create_shows_created_id_and_target_type(
    mcp_call, gm_connection, club_admin_connection, club
):
    _, secret = gm_connection
    change, _ = _propose(gm_connection[0], "shop_create", {"name": "Test Shop", "description": ""})
    change = approve(change, club_admin_connection[0].user)
    change.refresh_from_db()

    data = sc(mcp_call, secret, "list_proposed_changes", status="approved")
    rows = data["proposed_changes"]
    assert len(rows) == 1
    assert rows[0]["created_id"] == change.target_id
    assert rows[0]["target_type"] is not None
    assert rows[0]["target_type"].startswith("shops.")


def test_list_proposed_changes_bundle_child_absent_in_list_counted_in_parent(
    mcp_call, gm_connection, club_admin_connection, club
):
    """Create a parent change with a child (bundle). Child should not appear in list."""
    conn, secret = gm_connection

    # Create parent (bundle-like)
    parent = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="bundle",
        payload={"name": "Bundle"},
        status=ProposedChange.Status.PENDING,
    )
    # Create child
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_stock_update",  # use existing kind
        payload={"name": "Child Item"},
        status=ProposedChange.Status.PENDING,
        parent=parent,
        temp_id="item-1",
    )

    data = sc(mcp_call, secret, "list_proposed_changes", status="pending")
    rows = data["proposed_changes"]

    # Only parent should appear
    assert len(rows) == 1
    assert rows[0]["proposed_change_id"] == parent.pk

    # Parent should have children info
    assert rows[0]["children"] is not None
    assert len(rows[0]["children"]) == 1
    child_info = rows[0]["children"][0]
    assert child_info["temp_id"] == "item-1"
    assert child_info["kind"] == "shop_stock_update"
    assert child_info["status"] == "pending"
    assert child_info["created_id"] is None  # not approved yet


def test_list_proposed_changes_other_connection_not_included(
    mcp_call, gm_connection, other_club_gm_connection, club
):
    _, secret = gm_connection
    other_secret = other_club_gm_connection[1]

    # Create change with this connection
    _propose(gm_connection[0], "shop_create", {"name": "My Shop"})

    # This connection sees it
    data = sc(mcp_call, secret, "list_proposed_changes", status="all")
    assert len(data["proposed_changes"]) == 1

    # Other connection sees nothing
    data = sc(mcp_call, other_secret, "list_proposed_changes", status="all")
    assert data["proposed_changes"] == []


def test_list_proposed_changes_other_club_not_included(
    mcp_call, gm_connection, other_club_gm_connection, club, other_club
):
    conn, secret = gm_connection
    other_conn, other_secret = other_club_gm_connection

    _propose(conn, "shop_create", {"name": "My Shop"})
    _propose(other_conn, "shop_create", {"name": "Other Shop"})

    data = sc(mcp_call, secret, "list_proposed_changes", status="all")
    names = [r["payload"]["name"] for r in data["proposed_changes"]]
    assert names == ["My Shop"]


def test_list_proposed_changes_kind_filter_accepts_registry_kind(mcp_call, gm_connection, club):
    _, secret = gm_connection
    _propose(gm_connection[0], "shop_create", {"name": "Shop A"})
    _propose(gm_connection[0], "downtime_action_create", {"name": "Action A", "cost": 1})

    # Filter by kind from registry
    data = sc(mcp_call, secret, "list_proposed_changes", kind="shop_create", status="all")
    assert len(data["proposed_changes"]) == 1
    assert data["proposed_changes"][0]["kind"] == "shop_create"

    # Invalid kind rejected
    status, result = mcp_call(secret, "list_proposed_changes", kind="invalid_kind")
    assert status == 200
    assert result.get("isError") is True


# =============================================================================
# No-leak check: no gm_details string in dump of non-GM caller (direct calls)
# =============================================================================


def test_no_gm_details_leak_in_player_dump(gm_ctx, player_ctx, club):
    from agent_access.mcp.tools_lookup import get_item

    item = _make_item(club, name="Leak Test", gm_details="SECRET GM INFO")

    # get_item omits gm_details for non-GM callers
    dump = json.dumps(get_item(player_ctx, item.pk))

    assert "gm_details" not in dump
    assert "SECRET GM INFO" not in dump


# =============================================================================
# VALID_KINDS built from registry
# =============================================================================


def test_valid_kinds_matches_registry():
    from agent_access.mcp.tools_changes import _valid_kinds

    registry_kinds = {k.key for k in all_kinds()}
    assert _valid_kinds() == registry_kinds
    assert "shop_create" in _valid_kinds()
    assert "downtime_action_create" in _valid_kinds()


# =============================================================================
# Helper: test calling tool function directly with player AgentContext
# =============================================================================


def test_action_detail_called_directly_with_player_context(club, other_player, character):
    """Test action_detail helper directly with a player context (bypasses bearer auth)."""
    from agent_access.mcp.server import AgentContext
    from agent_access.mcp.tools_lookup import action_detail
    from agent_access.tokens import create_token

    member = Membership.objects.get(user=other_player, club=club)
    member.is_game_master = False
    member.is_club_admin = False
    member.save()
    conn = create_token(other_player, club, "Player agent")
    ctx = AgentContext(connection=conn, user=other_player, club=club)

    item = _make_item(club, name="Reward")
    action = _make_action_with_entries(
        club,
        entries_data=[
            {"label": "Good", "weight": 1, "coins": 100, "items": [{"item": item, "quantity": 1}]}
        ],
    )

    data = action_detail(ctx, action.pk)
    assert data["has_rewards"] is True
    assert len(data["entries"]) == 1
    assert data["entries"][0]["items"][0]["item_name"] == "Reward"


def test_get_item_called_directly_with_player_context(club, other_player):
    """Test get_item tool function directly with a player context."""
    from agent_access.mcp.server import AgentContext
    from agent_access.mcp.tools_lookup import get_item
    from agent_access.tokens import create_token

    member = Membership.objects.get(user=other_player, club=club)
    member.is_game_master = False
    member.is_club_admin = False
    member.save()
    conn = create_token(other_player, club, "Player agent")
    ctx = AgentContext(connection=conn, user=other_player, club=club)

    item = _make_item(club, name="Player Item", gm_details="GM SECRET")

    data = get_item(ctx, item.pk)
    assert "gm_details" not in data
    assert data["name"] == "Player Item"
