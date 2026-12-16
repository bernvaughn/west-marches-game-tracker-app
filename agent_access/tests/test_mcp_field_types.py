"""Tests for describe_mcp field types and the stacked price / weight field rules.

`describe_mcp` must report the real JSON-schema type of every tool field
(optional fields use `anyOf`, so the old `type`-or-"string" default misreported
integers, booleans and lists). It must also state that `value_cp` is the price
of `value_units` units, and explain every weight field the item reads return.
"""

from asgiref.sync import async_to_sync

from agent_access.mcp.server import server


class _MockContext:
    def __init__(self, connection, club, user):
        self.connection = connection
        self.club = club
        self.user = user


def _make_context(gm_connection):
    connection, _secret = gm_connection
    return _MockContext(connection, connection.club, connection.user)


def _registered_tools():
    """The MCP registry: name -> (description, input_schema)."""
    return {
        tool.name: (getattr(tool, "description", "") or "", getattr(tool, "input_schema", {}) or {})
        for tool in async_to_sync(server.list_tools)()
    }


def _expected_types(schema, defs=None):
    """Reference: the non-null types a raw JSON schema declares, plus nullability.

    Written independently of tools_describe._describe_type: walks `type`,
    `anyOf`/`oneOf` and `$ref` (resolved via $defs) and collects the types.
    """
    defs = defs or {}
    subs = []
    if isinstance(schema, dict):
        if "type" in schema:
            subs.append(schema)
        for combiner in ("anyOf", "oneOf"):
            subs.extend(s for s in (schema.get(combiner) or []) if isinstance(s, dict))
        if not subs:
            subs.append(schema)
    else:
        subs.append({})
    types = []
    nullable = False
    for sub in subs:
        ref = sub.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            target = defs.get(ref.rsplit("/", 1)[-1])
            if isinstance(target, dict):
                sub = target
        raw = sub.get("type")
        raw = raw if isinstance(raw, list) else [raw]
        for candidate in raw:
            if not isinstance(candidate, str):
                candidate = "any"
            if candidate == "null":
                nullable = True
            elif candidate not in types:
                types.append(candidate)
    return (types or ["any"]), nullable


def _expected_items_type(schema, defs=None):
    """Reference: the items type of the array branch of a schema ("any" if none)."""
    defs = defs or {}
    if not isinstance(schema, dict):
        return None
    branches = [schema] if "type" in schema else []
    for combiner in ("anyOf", "oneOf"):
        branches.extend(s for s in (schema.get(combiner) or []) if isinstance(s, dict))
    for branch in branches:
        if branch.get("type") == "array" and isinstance(branch.get("items"), dict):
            types, _nullable = _expected_types(branch["items"], defs)
            return "|".join(types)
    return None


# =============================================================================
# Every registered tool: field types match the raw schema, nothing misreported
# =============================================================================


def test_describe_mcp_field_types_match_raw_schemas_for_every_tool(gm_connection):
    """Every field of every registered tool reports its real schema type(s)."""
    from agent_access.mcp.tools_describe import describe_all

    result = describe_all(_make_context(gm_connection))
    described = {t["name"]: t for t in result["tools"]}
    registered = _registered_tools()
    assert set(described) == set(registered), "describe_mcp must list every registered tool"

    checked = 0
    for tool_name, tool in described.items():
        _description, schema = registered[tool_name]
        defs = schema.get("$defs") or {}
        props = schema.get("properties", {}) or {}
        fields = {f["name"]: f for f in tool["fields"]}
        assert set(fields) == set(props), f"{tool_name}: fields differ from the schema"
        for field_name, raw_schema in props.items():
            expected_types, expected_nullable = _expected_types(raw_schema, defs)
            field = fields[field_name]
            label = f"{tool_name}.{field_name}"
            assert field["type"] == "|".join(expected_types), label
            assert field["types"] == expected_types, label
            assert field["nullable"] is expected_nullable, label
            expected_items = _expected_items_type(raw_schema, defs)
            if expected_items is not None:
                assert field.get("items_type") == expected_items, label
            # The core regression: a non-string (or untyped) field must not
            # be reported as "string".
            if expected_types != ["string"]:
                assert field["type"] != "string", label
            checked += 1
    assert checked > 100, "expected to check many fields across all tools"


# =============================================================================
# Spot checks on the fields the task names
# =============================================================================


def test_describe_mcp_spot_check_field_types(gm_connection):
    """Named fields report integer / boolean / array / union, never "string"."""
    from agent_access.mcp.tools_describe import describe_all

    result = describe_all(_make_context(gm_connection))
    tools = {t["name"]: {f["name"]: f for f in t["fields"]} for t in result["tools"]}

    update = tools["propose_item_update"]
    assert update["value_cp"]["type"] == "integer"
    assert update["value_cp"]["types"] == ["integer"]
    assert update["value_cp"]["nullable"] is True
    assert update["value_units"]["type"] == "integer"
    assert update["is_stacked"]["type"] == "boolean"
    assert update["is_container"]["type"] == "boolean"

    item = tools["propose_item"]
    assert item["slots"]["type"] == "array"
    assert item["slots"]["items_type"] == "any"
    assert item["slots"]["nullable"] is True
    assert item["value_cp"]["type"] == "integer"
    assert item["value_cp"]["nullable"] is False
    assert item["coins_min_cp"]["type"] == "integer|string"
    assert item["coins_min_cp"]["types"] == ["integer", "string"]
    assert item["coins_min_cp"]["nullable"] is True

    bundle = tools["propose_bundle"]
    for name in ("items", "shops", "stock"):
        assert bundle[name]["type"] == "array", name
        assert bundle[name]["items_type"] == "object", name
    assert bundle["rotation"]["type"] == "object"
    assert bundle["action"]["type"] == "object"

    action = tools["propose_downtime_action"]
    assert action["entries"]["type"] == "array"
    assert action["entries"]["items_type"] == "object"
    assert action["cost"]["type"] == "integer"
    assert action["cost"]["nullable"] is True

    awards = tools["propose_awards"]
    assert awards["lines"]["type"] == "array"
    assert awards["lines"]["items_type"] == "object"  # $ref AwardLine resolves

    search = tools["search_items"]
    assert search["min_value_cp"]["type"] == "integer"
    assert search["compact"]["type"] == "boolean"
    assert tools["get_item"]["item_id"]["type"] == "integer"
    assert tools["get_item"]["item_id"]["nullable"] is False


def test_describe_mcp_types_over_the_wire(describe_via_mcp, gm_connection):
    """The MCP wire format carries the new type keys and the rule strings."""
    _, secret = gm_connection
    err, update = describe_via_mcp(secret, tool="propose_item_update")
    assert not err
    err, item = describe_via_mcp(secret, tool="propose_item")
    assert not err
    err, content = describe_via_mcp(secret, topic="items")
    assert not err
    tools = {"propose_item_update": update["tool"], "propose_item": item["tool"]}
    field = {f["name"]: f for f in tools["propose_item_update"]["fields"]}["value_cp"]
    assert field["type"] == "integer"
    assert field["types"] == ["integer"]
    assert field["nullable"] is True
    slots = {f["name"]: f for f in tools["propose_item"]["fields"]}["slots"]
    assert slots["type"] == "array"
    assert slots["items_type"] == "any"
    assert "price_rule" in content
    assert "value_units" in content["price_rule"]
    assert "weight_fields_rule" in content
    for weight_field in ("weight_hundredth_lb", "weight_lb", "weight", "weight_per_unit"):
        assert weight_field in content["weight_fields_rule"]


# =============================================================================
# Price and weight rules in the tool descriptions agents actually read
# =============================================================================


PRICE_RULE_MARKERS = (
    "value_cp is the price of value_units units",
    "value_cp=100",
    "value_units=20",
)
WEIGHT_FIELD_NAMES = (
    "weight_hundredth_lb",
    "weight_units",
    "weight_lb",
    "weight",
    "weight_per_unit",
)


def test_propose_tool_descriptions_state_the_stacked_price_rule():
    """propose_item, propose_item_update and propose_bundle state the price rule."""
    registered = _registered_tools()
    for tool_name in ("propose_item", "propose_item_update", "propose_bundle"):
        description = registered[tool_name][0]
        for marker in PRICE_RULE_MARKERS:
            assert marker in description, f"{tool_name}: missing {marker!r}"


def test_item_read_descriptions_explain_price_and_weight_fields():
    """get_item and search_items state the price rule and every weight field."""
    registered = _registered_tools()
    for tool_name in ("get_item", "search_items"):
        description = registered[tool_name][0]
        for marker in PRICE_RULE_MARKERS:
            assert marker in description, f"{tool_name}: missing {marker!r}"
        for weight_field in WEIGHT_FIELD_NAMES:
            assert weight_field in description, f"{tool_name}: missing {weight_field!r}"
        assert "not listed" in description, tool_name
        assert "single unit" in description, tool_name


def test_list_proposed_changes_describes_snapshot_weight_fields():
    """list_proposed_changes says item snapshots use weight_lb (string) + units."""
    registered = _registered_tools()
    description = registered["list_proposed_changes"][0]
    assert "weight_lb" in description
    assert "value_units" in description
    assert "weight_hundredth_lb" in description


def test_describe_mcp_returns_price_and_weight_fields_rules(gm_connection):
    """describe_mcp returns price_rule and weight_fields_rule strings."""
    from agent_access.mcp.tools_describe import describe_mcp

    result = describe_mcp(_make_context(gm_connection), topic="items")
    for marker in PRICE_RULE_MARKERS:
        assert marker in result["price_rule"]
    for weight_field in WEIGHT_FIELD_NAMES:
        assert weight_field in result["weight_fields_rule"]
