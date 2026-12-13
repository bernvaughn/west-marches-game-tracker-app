"""Contract tests for starting equipment describe_mcp and field help (A30, A51)."""

import pytest
from asgiref.sync import async_to_sync

from agent_access.field_help import field_help, field_label
from agent_access.mcp.limits import (
    COIN_UNIT_SENTENCE,
    MAGIC_BANDS,
    MAX_CHOICE_GROUP,
    MAX_LINE_QUANTITY,
    MAX_STARTING_LINES,
    STARTING_KIND_TOOLS,
    STARTING_LEVEL_MAX,
    STARTING_LEVEL_MIN,
    STARTING_READ_TOOL,
)
from agent_access.mcp.server import server

pytestmark = [
    pytest.mark.story("A30"),
    pytest.mark.story("A51"),
    pytest.mark.django_db,
]


def _registered_tools():
    return {getattr(t, "name", "") for t in async_to_sync(server.list_tools)()}


def test_every_starting_kind_has_a_tool_map_entry():
    """Every kind whose key starts with 'starting_' has an entry in STARTING_KIND_TOOLS."""
    from agent_access.change_kinds import all_kinds

    for kind in all_kinds():
        if kind.key.startswith("starting_"):
            assert kind.key in STARTING_KIND_TOOLS, (
                f"kind {kind.key!r} has no STARTING_KIND_TOOLS entry"
            )


def test_every_mapped_tool_is_registered():
    """Every tool name mapped in STARTING_KIND_TOOLS is registered on the MCP server."""
    registered = _registered_tools()
    for _kind_key, tool_name in STARTING_KIND_TOOLS.items():
        assert tool_name in registered, (
            f"tool {tool_name!r} for kind {_kind_key!r} is not registered on the server"
        )


def _tool_by_name(name):
    for t in async_to_sync(server.list_tools)():
        if getattr(t, "name", "") == name:
            return t
    return None


def test_every_starting_tool_has_description():
    """Every starting tool has a non-empty description."""
    for _kind_key, tool_name in STARTING_KIND_TOOLS.items():
        tool = _tool_by_name(tool_name)
        assert tool is not None, f"tool {tool_name!r} not found"
        desc = getattr(tool, "description", "") or ""
        assert desc, f"tool {tool_name!r} has no description"


def test_coin_tools_say_copper():
    """Tools that take coins_cp mention copper in their description."""
    coin_tools = {
        "propose_starting_class_entry",
        "propose_starting_background_entry",
        "propose_starting_level_grant",
    }
    for _kind_key, tool_name in STARTING_KIND_TOOLS.items():
        if tool_name not in coin_tools:
            continue
        tool = _tool_by_name(tool_name)
        desc = (getattr(tool, "description", "") or "").lower()
        assert "copper" in desc, f"tool {tool_name!r} description does not mention copper"


def test_every_starting_field_has_label_and_help():
    """Every field of every starting tool has a label and help text in FIELD_HELP."""
    from agent_access.change_kinds import all_kinds

    for kind in all_kinds():
        key = kind.key
        if not key.startswith("starting_"):
            continue
        tool_name = STARTING_KIND_TOOLS[key]
        tool = _tool_by_name(tool_name)
        assert tool is not None, f"tool {tool_name!r} not found for kind {key!r}"
        schema = getattr(tool, "input_schema", {}) or {}
        props = schema.get("properties", {}) or {}
        for field_name in props:
            label = field_label(field_name)
            help_text = field_help(field_name)
            assert label != field_name, f"field {field_name!r} has no label (label == key)"
            assert help_text != "", f"field {field_name!r} has no help text"


def test_stored_payload_keys_have_label_and_help():
    """Stored payload keys of each starting kind have label and help in FIELD_HELP."""
    payload_keys_by_kind = {
        "starting_class_entry": [
            "class_name",
            "min_level",
            "max_level",
            "coins_cp",
            "lines",
            "template",
            "entry_id",
        ],
        "starting_class_entry_remove": ["entry_id"],
        "starting_background_entry": ["background", "coins_cp", "lines", "template", "entry_id"],
        "starting_background_entry_remove": ["entry_id"],
        "starting_level_grant": [
            "min_level",
            "max_level",
            "coins_cp",
            "coin_bag_item_id",
            "template",
        ],
        "starting_magic_entitlement": ["min_level", "max_level", "rarities", "template"],
        "starting_level_remove": ["table", "template", "min_level", "max_level"],
        "starting_magic_remove": ["table", "template", "min_level", "max_level"],
    }
    for kind_key, keys in payload_keys_by_kind.items():
        for field_name in keys:
            label = field_label(field_name)
            help_text = field_help(field_name)
            assert label != field_name, f"field {field_name!r} (kind {kind_key!r}) has no label"
            assert help_text != "", f"field {field_name!r} (kind {kind_key!r}) has no help text"


class _FakeCtx:
    def __init__(self, club):
        self.club = club


def _describe_mcp(club):
    from agent_access.mcp.tools_describe import describe_mcp

    return describe_mcp(_FakeCtx(club))


def test_describe_mcp_lists_starting_equipment_tables(club):
    """describe_mcp returns starting_equipment_tables with the eight kinds, read tool,
    max_starting_lines 50, level range 2-20, four magic bands, and coin sentence."""
    result = _describe_mcp(club)
    tables = result["starting_equipment_tables"]

    assert tables["read_tool"] == STARTING_READ_TOOL

    kind_keys = {k["key"] for k in tables["kinds"]}
    for expected_key in STARTING_KIND_TOOLS:
        assert expected_key in kind_keys, (
            f"kind {expected_key!r} missing from starting_equipment_tables"
        )

    for kind_info in tables["kinds"]:
        assert "key" in kind_info
        assert "label" in kind_info
        assert "tool" in kind_info
        assert "fields" in kind_info
        assert kind_info["tool"] == STARTING_KIND_TOOLS[kind_info["key"]]

    limits = tables["limits"]
    assert limits["max_starting_lines"] == MAX_STARTING_LINES
    assert limits["max_line_quantity"] == MAX_LINE_QUANTITY
    assert limits["max_choice_group"] == MAX_CHOICE_GROUP
    assert limits["starting_level_min"] == STARTING_LEVEL_MIN
    assert limits["starting_level_max"] == STARTING_LEVEL_MAX

    magic_bands = tables["magic_bands"]
    assert magic_bands == [list(band) for band in MAGIC_BANDS]

    assert tables["coin_rule"] == COIN_UNIT_SENTENCE


def test_describe_mcp_limits_has_starting_keys(club):
    """describe_mcp limits include the new starting equipment keys."""
    result = _describe_mcp(club)
    limits = result["limits"]
    assert limits["max_starting_lines"] == MAX_STARTING_LINES
    assert limits["max_line_quantity"] == MAX_LINE_QUANTITY
    assert limits["max_choice_group"] == MAX_CHOICE_GROUP
    assert limits["starting_level_min"] == STARTING_LEVEL_MIN
    assert limits["starting_level_max"] == STARTING_LEVEL_MAX


def test_describe_mcp_allowed_values_has_magic_bands(club):
    """describe_mcp allowed_values includes magic_bands."""
    result = _describe_mcp(club)
    allowed = result["allowed_values"]
    assert "magic_bands" in allowed
    # LIMITS["magic_bands"] is a tuple of dicts with min_level/max_level
    expected_bands = [{"min_level": lo, "max_level": hi} for lo, hi in MAGIC_BANDS]
    assert allowed["magic_bands"] == expected_bands


def test_read_tool_is_registered_and_described(club):
    """list_starting_equipment is required in describe_mcp: read only, its
    description mentions copper, and `template` is an optional string with default ""."""
    result = _describe_mcp(club)
    tool_names = {t["name"] for t in result["tools"]}
    assert STARTING_READ_TOOL in tool_names, f"{STARTING_READ_TOOL!r} is not registered"
    read_tool = next(t for t in result["tools"] if t["name"] == STARTING_READ_TOOL)
    assert read_tool["description"], "read tool has no description"
    assert read_tool["read_only"] is True
    assert "copper" in read_tool["description"].lower()

    fields = {f["name"]: f for f in read_tool["fields"]}
    assert "template" in fields, "read tool has no `template` field"
    template_field = fields["template"]
    assert template_field["type"] == "string"
    assert template_field["required"] is False
    assert template_field["default"] == ""


def test_new_kind_without_map_entry_fails():
    """A new starting kind added to the registry without a map entry fails the test."""
    from agent_access.change_kinds import all_kinds

    for kind in all_kinds():
        if kind.key.startswith("starting_") and kind.key not in STARTING_KIND_TOOLS:
            pytest.fail(f"kind {kind.key!r} has no STARTING_KIND_TOOLS entry")
