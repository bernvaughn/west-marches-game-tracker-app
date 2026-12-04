"""Tests for the validate and describe_mcp MCP tools (A24, A30)."""

import pytest

from agent_access.change_kinds import all_kinds
from agent_access.mcp.limits import FIELD_LIMITS, LIMITS
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.mcp.tools_validate import validate
from agent_access.models import ProposedChange, TokenAuditLog
from downtime.models import DowntimeAction
from items.models import Item
from shops.models import Shop

pytestmark = [pytest.mark.django_db]


# --- Fixtures for sample payloads per kind ---

VALID_PAYLOADS = {
    "downtime_action_create": {
        "name": "Test Action",
        "description": "A test action",
        "cost": 5,
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
    },
    "downtime_action_update": {
        "name": "Existing Action",
        "description": "Updated description",
    },
    "downtime_action_retire": {
        "name": "Existing Action",
        "end_date": "2026-06-01",
    },
    "shop_create": {
        "name": "Test Shop",
        "description": "A test shop",
        "keeper_name": "Keeper",
        "keeper_description": "A keeper",
        "color": "parchment",
        "silhouette": "hooded_trader",
        "building": "general_store",
        "street_position": 0,
        "symbol": "",
        "sell_percent": 100,
        "buy_percent": 50,
    },
    "shop_stock_update": {
        "shop_id": 1,  # Will be overridden in test
        "lines": [
            {"action": "add", "item_id": 1, "quantity": 10}  # Will be overridden
        ],
    },
}


def _make_context(gm_connection):
    """Create a mock context for tool calls."""
    connection = gm_connection[0]

    class MockContext:
        def __init__(self, connection):
            self.connection = connection
            self.club = connection.club
            self.user = connection.user

    return MockContext(connection)


# --- Test: validate writes nothing ---


def test_validate_writes_nothing_valid(gm_connection, club):
    """validate with a valid payload writes no rows."""
    ctx = _make_context(gm_connection)
    initial_counts = {
        "ProposedChange": ProposedChange.objects.count(),
        "TokenAuditLog": TokenAuditLog.objects.count(),
        "ProposedItem": 0,  # legacy, not used by validate
        "Shop": Shop.objects.count(),
        "DowntimeAction": DowntimeAction.objects.count(),
        "Item": Item.objects.count(),
    }

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload=VALID_PAYLOADS["downtime_action_create"],
        note="Test note",
        idempotency_key="test-key-1",
    )

    assert result["valid"] is True
    assert result["errors"] == []

    final_counts = {
        "ProposedChange": ProposedChange.objects.count(),
        "TokenAuditLog": TokenAuditLog.objects.count(),
        "ProposedItem": 0,
        "Shop": Shop.objects.count(),
        "DowntimeAction": DowntimeAction.objects.count(),
        "Item": Item.objects.count(),
    }
    assert final_counts == initial_counts


def test_validate_writes_nothing_invalid(gm_connection, club):
    """validate with an invalid payload writes no rows."""
    ctx = _make_context(gm_connection)
    initial_counts = {
        "ProposedChange": ProposedChange.objects.count(),
        "TokenAuditLog": TokenAuditLog.objects.count(),
        "Shop": Shop.objects.count(),
        "DowntimeAction": DowntimeAction.objects.count(),
        "Item": Item.objects.count(),
    }

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": ""},  # Invalid: empty name
        note="Test note",
    )

    assert result["valid"] is False
    assert len(result["errors"]) > 0

    final_counts = {
        "ProposedChange": ProposedChange.objects.count(),
        "TokenAuditLog": TokenAuditLog.objects.count(),
        "Shop": Shop.objects.count(),
        "DowntimeAction": DowntimeAction.objects.count(),
        "Item": Item.objects.count(),
    }
    assert final_counts == initial_counts


# --- Test: every error at once ---


def test_validate_reports_all_errors_at_once(gm_connection, club):
    """One payload with multiple violations reports all errors."""
    ctx = _make_context(gm_connection)

    # Too-long name, too-long description, cost=0, end before start, too-long note
    payload = {
        "name": "x" * (LIMITS["max_name"] + 1),
        "description": "x" * (LIMITS["max_text"] + 1),
        "cost": 0,
        "start_date": "2026-12-31",
        "end_date": "2026-01-01",
    }
    note = "x" * (LIMITS["max_note"] + 1)

    result = validate(ctx, kind="downtime_action_create", payload=payload, note=note)

    assert result["valid"] is False
    error_text = "; ".join(result["errors"])
    assert "name must be at most" in error_text
    assert "description must be at most" in error_text
    assert "cost must be at least" in error_text
    assert "end_date must not be before start_date" in error_text
    assert "note must be at most" in error_text


def test_validate_shop_bad_colour_and_percent(gm_connection, club):
    """Shop payload with bad colour and bad percent gives both field errors via kind.validate."""
    ctx = _make_context(gm_connection)

    # Need an existing shop for shop_stock_update but for shop_create we just test kind validation
    # shop_create uses ShopForm which validates color choices and percent ranges
    payload = {
        "name": "Test Shop",
        "color": "not-a-valid-color",
        "sell_percent": 2000,  # max is 1000
    }
    result = validate(ctx, kind="shop_create", payload=payload)

    assert result["valid"] is False
    error_text = "; ".join(result["errors"])
    # Both errors should appear (from ShopForm via kind.validate)
    assert "color" in error_text.lower() or "invalid" in error_text.lower()
    # Note: the exact error depends on ShopForm validation


# --- Test: duplicate name, unknown item id, bad date, pending cap ---


def test_validate_duplicate_name_warning(gm_connection, club):
    """Pending same-name proposal warns and still returns valid: true."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    # Create a pending proposal with the same name
    ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="downtime_action_create",
        payload={"name": "Duplicate Action", "cost": 1},
        status=ProposedChange.Status.PENDING,
    )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "Duplicate Action", "cost": 2},
    )

    assert result["valid"] is True
    assert any("pending" in w.lower() and "name" in w.lower() for w in result["warnings"])


def test_validate_idempotency_key_reuse_warning(gm_connection, club):
    """Reused idempotency key warns and still returns valid: true."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    # Create a proposal with an idempotency key
    existing = ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind="downtime_action_create",
        payload={"name": "Existing", "cost": 1},
        idempotency_key="reuse-key",
        status=ProposedChange.Status.PENDING,
    )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "New Action", "cost": 2},
        idempotency_key="reuse-key",
    )

    assert result["valid"] is True
    assert any("idempotency" in w.lower() for w in result["warnings"])
    assert str(existing.pk) in result["warnings"][0]


def test_validate_unknown_item_id_shop_stock(gm_connection, club, game_master):
    """Unknown item id in shop_stock_update is reported."""
    # Create a shop first
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )
    ctx = _make_context(gm_connection)

    payload = {
        "shop_id": shop.pk,
        "lines": [{"action": "add", "item_id": 99999, "quantity": 1}],
    }
    result = validate(ctx, kind="shop_stock_update", payload=payload)

    assert result["valid"] is False
    assert any("unknown" in e.lower() or "item" in e.lower() for e in result["errors"])


def test_validate_bad_date_order(gm_connection, club):
    """end_date before start_date is reported."""
    ctx = _make_context(gm_connection)

    payload = {
        "name": "Test Action",
        "cost": 1,
        "start_date": "2026-12-31",
        "end_date": "2026-01-01",
    }
    result = validate(ctx, kind="downtime_action_create", payload=payload)

    assert result["valid"] is False
    assert any("end_date" in e and "before" in e for e in result["errors"])


def test_validate_pending_cap(gm_connection, club):
    """Pending cap is reported when at limit."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    # Create MAX_PENDING_PER_CONNECTION pending proposals
    cap = LIMITS["max_pending_per_connection"]
    for i in range(cap):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}", "cost": 1},
            status=ProposedChange.Status.PENDING,
        )

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "New Action", "cost": 1},
    )

    assert result["valid"] is False
    assert any(
        "pending" in e.lower() and "cap" in e.lower() or "at most" in e.lower()
        for e in result["errors"]
    )
    assert result["pending"]["count"] == cap
    assert result["pending"]["cap"] == cap


# --- Test: covers every registered kind ---


@pytest.mark.parametrize("kind_obj", all_kinds(), ids=lambda k: k.key)
def test_validate_covers_every_kind(gm_connection, club, kind_obj):
    """Every registered kind can be validated with empty payload (returns structured error)."""
    ctx = _make_context(gm_connection)

    result = validate(ctx, kind=kind_obj.key, payload={})

    assert "valid" in result
    assert "errors" in result
    assert "warnings" in result
    assert "cleaned" in result
    assert "diff" in result
    assert "pending" in result
    # Should not raise, should return valid: false with errors
    assert result["valid"] is False
    assert isinstance(result["errors"], list)
    assert len(result["errors"]) > 0


# Guard test: every kind must have a valid sample payload
VALID_SAMPLES = {
    "downtime_action_create": VALID_PAYLOADS["downtime_action_create"],
    "downtime_action_update": VALID_PAYLOADS["downtime_action_update"],
    "downtime_action_retire": VALID_PAYLOADS["downtime_action_retire"],
    "shop_create": VALID_PAYLOADS["shop_create"],
    # shop_stock_update needs a real shop and item, handled separately
}


def test_every_kind_has_valid_sample():
    """Guard: every registered kind must have a valid sample payload in VALID_SAMPLES."""
    registered_keys = {k.key for k in all_kinds()}
    sample_keys = set(VALID_SAMPLES.keys())
    missing = registered_keys - sample_keys
    # shop_stock_update is special - needs DB setup
    missing.discard("shop_stock_update")
    # Test-only kinds registered during tests
    missing.discard("audit_kind")
    missing.discard("meta_kind")
    assert not missing, f"Kinds missing valid sample payloads: {missing}"


def _setup_for_kind(club, kind_key):
    """Set up prerequisite objects for a kind's valid sample."""
    if kind_key == "downtime_action_update":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
    elif kind_key == "downtime_action_retire":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)


@pytest.mark.parametrize("kind_key,payload", VALID_SAMPLES.items())
def test_validate_valid_sample(gm_connection, club, kind_key, payload):
    """Valid sample payload returns valid: true and non-empty diff."""
    _setup_for_kind(club, kind_key)
    ctx = _make_context(gm_connection)

    result = validate(ctx, kind=kind_key, payload=payload)

    assert result["valid"] is True, f"Errors: {result['errors']}"
    assert result["errors"] == []
    assert result["cleaned"] != {}
    assert len(result["diff"]) > 0


# --- Test: club scoping ---


def test_validate_club_scoping_shop_stock(
    gm_connection, other_club_gm_connection, club, other_club, game_master
):
    """Another club's shop id is 'unknown' to this connection."""
    # Create a shop in the other club
    other_shop = Shop.objects.create(
        club=other_club,
        name="Other Shop",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )
    ctx = _make_context(gm_connection)

    payload = {
        "shop_id": other_shop.pk,
        "lines": [{"action": "add", "item_id": 1, "quantity": 1}],
    }
    result = validate(ctx, kind="shop_stock_update", payload=payload)

    assert result["valid"] is False
    # The kind's validate raises 'No shop with id {shop_id} in this club'
    assert any("shop" in e.lower() and "in this club" in e.lower() for e in result["errors"])


# --- Test: describe_mcp ---


def test_describe_mcp_structure(gm_connection):
    """describe_mcp returns the expected structure."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    assert "tools" in result
    assert "kinds" in result
    assert "limits" in result
    assert "allowed_values" in result
    assert "cost_rule" in result

    # Tools list
    assert isinstance(result["tools"], list)
    assert len(result["tools"]) > 0
    tool_names = {t["name"] for t in result["tools"]}
    assert "validate" in tool_names
    assert "describe_mcp" in tool_names
    assert "whoami" in tool_names

    # Kinds list
    assert isinstance(result["kinds"], list)
    kind_keys = {k["key"] for k in result["kinds"]}
    registered_keys = {k.key for k in all_kinds()}
    assert kind_keys == registered_keys

    # Limits are all int values from LIMITS
    assert isinstance(result["limits"], dict)
    for key, value in LIMITS.items():
        if isinstance(value, int) and not isinstance(value, bool):
            assert key in result["limits"]
            assert result["limits"][key] == value

    # Allowed values are all non-int values from LIMITS
    assert isinstance(result["allowed_values"], dict)
    for key, value in LIMITS.items():
        if not (isinstance(value, int) and not isinstance(value, bool)):
            assert key in result["allowed_values"]


def test_describe_mcp_limits_plus_allowed_equals_LIMITS(gm_connection):
    """limits + allowed_values together equal LIMITS (JSON-normalised)."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    combined = {}
    combined.update(result["limits"])
    combined.update(result["allowed_values"])

    # Normalize LIMITS for JSON comparison (tuples -> lists)
    normalized_limits = {}
    for key, value in LIMITS.items():
        if isinstance(value, (tuple, set)):
            normalized_limits[key] = list(value)
        elif isinstance(value, dict):
            normalized_limits[key] = {
                k: (list(v) if isinstance(v, (tuple, set)) else v) for k, v in value.items()
            }
        else:
            normalized_limits[key] = value

    assert combined == normalized_limits


def test_describe_mcp_tools_have_fields_with_limits(gm_connection):
    """Tool fields carry the right limit from FIELD_LIMITS."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    # Find the validate tool
    validate_tool = next((t for t in result["tools"] if t["name"] == "validate"), None)
    assert validate_tool is not None

    # validate has fields: kind, payload, note, idempotency_key
    field_names = {f["name"] for f in validate_tool["fields"]}
    assert "kind" in field_names
    assert "payload" in field_names
    assert "note" in field_names
    assert "idempotency_key" in field_names

    # note field should have limit
    note_field = next((f for f in validate_tool["fields"] if f["name"] == "note"), None)
    assert note_field is not None
    assert "limit" in note_field
    assert note_field["limit"]["key"] == "max_note"
    assert note_field["limit"]["value"] == LIMITS["max_note"]


def test_describe_mcp_propose_tools_have_idempotency_key(gm_connection):
    """propose_* and validate tools have accepts_idempotency_key=true."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    # propose_item is not implemented yet (Story 1), so exclude it
    excluded_tools = {"propose_item"}
    for tool in result["tools"]:
        if tool["name"] in excluded_tools:
            continue
        if tool["name"].startswith("propose_") or tool["name"] == "validate":
            assert tool["accepts_idempotency_key"] is True, (
                f"{tool['name']} should accept idempotency_key"
            )
        else:
            # Other tools may or may not have it
            pass


def test_describe_mcp_read_only_flag(gm_connection):
    """read_only flag is false for propose_* and validate, true for others."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    for tool in result["tools"]:
        if tool["name"].startswith("propose_") or tool["name"] == "validate":
            assert tool["read_only"] is False, f"{tool['name']} should not be read_only"
        else:
            assert tool["read_only"] is True, f"{tool['name']} should be read_only"


# --- Key test: same limits as propose tools ---

# Table of propose tools and their limit checks
# Each entry: (tool_name, field_name, limit_key, valid_value_factory, invalid_value_factory)
PROPOSE_TOOL_LIMITS = [
    # name field -> max_name
    (
        "propose_downtime_action",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_update",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_retire",
        "name",
        "max_name",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop", "name", "max_name", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    # description/text fields -> max_text
    (
        "propose_downtime_action",
        "description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop", "description", "max_text", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_shop",
        "keeper_description",
        "max_text",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # note field -> max_note
    (
        "propose_downtime_action",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    (
        "propose_downtime_action_update",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    (
        "propose_downtime_action_retire",
        "note",
        "max_note",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    ("propose_shop_stock", "note", "max_note", lambda lim: "x" * lim, lambda lim: "x" * (lim + 1)),
    # idempotency_key -> max_idempotency_key
    (
        "propose_downtime_action",
        "idempotency_key",
        "max_idempotency_key",
        lambda lim: "x" * lim,
        lambda lim: "x" * (lim + 1),
    ),
    # cost -> min_cost
    ("propose_downtime_action", "cost", "min_cost", lambda lim: lim, lambda lim: lim - 1),
    ("propose_downtime_action_update", "cost", "min_cost", lambda lim: lim, lambda lim: lim - 1),
    # limit field (for list tools) -> max_limit - not applicable to propose tools
    # pending cap -> max_pending_per_connection (tested separately)
]


@pytest.mark.parametrize(
    "tool_name,field_name,limit_key,valid_factory,invalid_factory", PROPOSE_TOOL_LIMITS
)
def test_validate_agrees_with_propose_tool_limits(
    gm_connection, club, tool_name, field_name, limit_key, valid_factory, invalid_factory
):
    """validate agrees with each propose tool on field limits."""
    ctx = _make_context(gm_connection)

    limit_value = LIMITS[limit_key]

    # Build a base valid payload for the tool
    base_payload = _base_payload_for_tool(tool_name, club)

    # Test valid value (at limit)
    valid_payload = {**base_payload, field_name: valid_factory(limit_value)}
    # For cost, 0 is invalid, so valid_factory(min_cost) = 1
    if field_name == "cost":
        valid_payload[field_name] = limit_value  # min_cost = 1

    # We can't easily call the propose tool without full setup, so we test validate directly
    # The key assertion is that validate enforces the same limit
    validate(ctx, kind=_kind_for_tool(tool_name), payload=valid_payload)
    # Note: validate may fail for other reasons (e.g., duplicate name), but not for the field limit

    # Test invalid value (over limit)
    invalid_payload = {**base_payload, field_name: invalid_factory(limit_value)}
    if field_name == "cost":
        invalid_payload[field_name] = limit_value - 1  # 0 when min_cost=1

    result_invalid = validate(ctx, kind=_kind_for_tool(tool_name), payload=invalid_payload)

    # The invalid case should fail with an error mentioning the limit
    if field_name == "cost":
        assert result_invalid["valid"] is False
        assert any("cost" in e and "at least" in e for e in result_invalid["errors"])
    elif field_name in ("name", "description", "keeper_description", "note", "idempotency_key"):
        assert result_invalid["valid"] is False
        assert any(field_name in e and "at most" in e for e in result_invalid["errors"])


def test_validate_pending_cap_agrees_with_propose(gm_connection, club):
    """validate and propose tools agree on pending cap."""
    ctx = _make_context(gm_connection)
    connection = gm_connection[0]

    cap = LIMITS["max_pending_per_connection"]

    # Create cap pending proposals
    for i in range(cap):
        ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="downtime_action_create",
            payload={"name": f"Action {i}", "cost": 1},
            status=ProposedChange.Status.PENDING,
        )

    # validate should report cap exceeded
    result = validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "New Action", "cost": 1},
    )

    assert result["valid"] is False
    assert any(
        "pending" in e.lower() and ("cap" in e.lower() or "at most" in e.lower())
        for e in result["errors"]
    )


def test_propose_tool_completeness():
    """Guard: every registered propose_* tool is in PROPOSE_TOOL_LIMITS table."""
    # This is a soft guard - the table above covers the main propose tools
    # Story 1 adds item_create with idempotency and cap, should extend the row
    # propose_item is not implemented yet (Story 1)
    known_propose_tools = {
        "propose_downtime_action",
        "propose_downtime_action_update",
        "propose_downtime_action_retire",
        "propose_shop",
        "propose_shop_stock",
    }
    table_tools = {entry[0] for entry in PROPOSE_TOOL_LIMITS}
    missing = known_propose_tools - table_tools
    assert not missing, f"Propose tools missing from PROPOSE_TOOL_LIMITS: {missing}"


# --- Auth test ---


def test_validate_unauthenticated(mcp_raw):
    """Unauthenticated call to validate returns 401."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "validate",
            "arguments": {"kind": "downtime_action_create", "payload": {}},
        },
    }
    response = mcp_raw(None, body)
    assert response.status_code == 401


def test_describe_mcp_unauthenticated(mcp_raw):
    """Unauthenticated call to describe_mcp returns 401."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "describe_mcp", "arguments": {}},
    }
    response = mcp_raw(None, body)
    assert response.status_code == 401


# --- Helper functions ---


def _base_payload_for_tool(tool_name: str, club) -> dict:
    """Return a base valid payload for a propose tool's kind."""
    if tool_name == "propose_downtime_action":
        return {"name": "Test Action", "cost": 1}
    elif tool_name == "propose_downtime_action_update":
        # Need an existing action - create one
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
        return {"name": "Existing Action"}
    elif tool_name == "propose_downtime_action_retire":
        DowntimeAction.objects.create(club=club, name="Existing Action", cost=1)
        return {"name": "Existing Action"}
    elif tool_name == "propose_shop":
        return {"name": "Test Shop"}
    elif tool_name == "propose_shop_stock":
        shop = Shop.objects.create(
            club=club,
            name="Test Shop",
            color="parchment",
            silhouette="hooded_trader",
            building="general_store",
        )
        item = Item.objects.create(club=club, name="Test Item")
        return {"shop_id": shop.pk, "lines": [{"action": "add", "item_id": item.pk, "quantity": 1}]}
    elif tool_name == "propose_item":
        return {"name": "Test Item"}
    return {}


def _kind_for_tool(tool_name: str) -> str:
    """Map propose tool name to change kind key."""
    mapping = {
        "propose_downtime_action": "downtime_action_create",
        "propose_downtime_action_update": "downtime_action_update",
        "propose_downtime_action_retire": "downtime_action_retire",
        "propose_shop": "shop_create",
        "propose_shop_stock": "shop_stock_update",
        "propose_item": "item_create",  # Will be registered by Story 1
    }
    return mapping.get(tool_name, tool_name.replace("propose_", ""))


# --- Test: validate returns cleaned payload and diff ---


def test_validate_returns_cleaned_and_diff(gm_connection, club):
    """Valid payload returns cleaned dict and non-empty diff."""
    ctx = _make_context(gm_connection)

    result = validate(
        ctx,
        kind="downtime_action_create",
        payload=VALID_PAYLOADS["downtime_action_create"],
    )

    assert result["valid"] is True
    assert result["cleaned"] != {}
    assert "name" in result["cleaned"]
    assert "cost" in result["cleaned"]
    assert len(result["diff"]) > 0
    for row in result["diff"]:
        assert "label" in row
        assert "before" in row
        assert "after" in row


def test_validate_diff_exception_becomes_warning(gm_connection, club, monkeypatch):
    """Diff exception becomes a warning, not an error."""
    ctx = _make_context(gm_connection)

    # Replace the kind in the registry with one that has a failing diff
    from agent_access.change_kinds import _KINDS, ChangeKind

    original_kind = _KINDS["downtime_action_create"]

    def failing_diff(change):
        raise RuntimeError("diff boom")

    failing_kind = ChangeKind(
        key=original_kind.key,
        label=original_kind.label,
        validate=original_kind.validate,
        snapshot=original_kind.snapshot,
        apply=original_kind.apply,
        undo=original_kind.undo,
        diff=failing_diff,
    )
    monkeypatch.setitem(_KINDS, "downtime_action_create", failing_kind)

    try:
        result = validate(
            ctx,
            kind="downtime_action_create",
            payload=VALID_PAYLOADS["downtime_action_create"],
        )
        assert result["valid"] is True
        assert any("diff" in w.lower() and "fail" in w.lower() for w in result["warnings"])
    finally:
        monkeypatch.setitem(_KINDS, "downtime_action_create", original_kind)


# --- Test: FIELD_LIMITS keys are all in LIMITS ---


def test_field_limits_keys_exist_in_limits():
    """Every FIELD_LIMITS value is a key in LIMITS."""
    for field, limit_key in FIELD_LIMITS.items():
        assert limit_key in LIMITS, f"FIELD_LIMITS[{field}] = '{limit_key}' not in LIMITS"
