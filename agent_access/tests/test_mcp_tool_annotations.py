"""Tests for MCP tool annotations (readOnlyHint, destructiveHint, openWorldHint)."""

import pytest
from asgiref.sync import async_to_sync

from agent_access.mcp.server import server
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.models import ProposedChange
from agent_access.tests.test_mcp_endpoint import rpc

pytestmark = [pytest.mark.django_db]


def _make_context(gm_connection):
    """Create a mock context for tool calls."""
    connection = gm_connection[0]

    class MockContext:
        def __init__(self, connection):
            self.connection = connection
            self.club = connection.club
            self.user = connection.user

    return MockContext(connection)


def test_every_tool_has_annotations(gm_connection):
    """Every registered tool has annotations with read_only_hint,
    destructive_hint, open_world_hint."""
    tools = async_to_sync(server.list_tools)()
    for tool in tools:
        annotations = getattr(tool, "annotations", None)
        assert annotations is not None, f"Tool {tool.name} has no annotations"
        # Values should be bools, not None
        assert annotations.read_only_hint is not None, f"Tool {tool.name} has None read_only_hint"
        assert annotations.destructive_hint is not None, (
            f"Tool {tool.name} has None destructive_hint"
        )
        assert annotations.open_world_hint is not None, f"Tool {tool.name} has None open_world_hint"


def test_tools_list_returns_readonly_hint_over_http(mcp_raw, gm_connection):
    """tools/list over HTTP returns readOnlyHint for list_shops (true) and propose_shop (false)."""
    _, secret = gm_connection

    response = mcp_raw(secret, rpc("tools/list"))
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]

    # Find list_shops, propose_shop, and update_pending_proposal
    list_shops = next((t for t in tools if t["name"] == "list_shops"), None)
    propose_shop = next((t for t in tools if t["name"] == "propose_shop"), None)
    update_pending = next((t for t in tools if t["name"] == "update_pending_proposal"), None)

    assert list_shops is not None, "list_shops tool not found"
    assert propose_shop is not None, "propose_shop tool not found"
    assert update_pending is not None, "update_pending_proposal tool not found"

    # Check wire annotations (camelCase as sent over HTTP)
    for tool in (list_shops, propose_shop, update_pending):
        assert "annotations" in tool, f"{tool['name']} missing annotations in wire response"
        ann = tool["annotations"]
        assert "readOnlyHint" in ann, f"{tool['name']} missing readOnlyHint"
        assert "destructiveHint" in ann, f"{tool['name']} missing destructiveHint"
        assert "openWorldHint" in ann, f"{tool['name']} missing openWorldHint"

    assert list_shops["annotations"]["readOnlyHint"] is True, (
        "list_shops should have readOnlyHint true"
    )
    assert propose_shop["annotations"]["readOnlyHint"] is False, (
        "propose_shop should have readOnlyHint false"
    )
    assert update_pending["annotations"]["readOnlyHint"] is False, (
        "update_pending_proposal should have readOnlyHint false"
    )
    # destructiveHint and openWorldHint should be false for all tools
    for tool in (list_shops, propose_shop, update_pending):
        assert tool["annotations"]["destructiveHint"] is False
        assert tool["annotations"]["openWorldHint"] is False

    # Optional: assert every listed tool has the three hints
    for tool in tools:
        assert "annotations" in tool, f"{tool['name']} missing annotations"
        ann = tool["annotations"]
        assert "readOnlyHint" in ann, f"{tool['name']} missing readOnlyHint"
        assert "destructiveHint" in ann, f"{tool['name']} missing destructiveHint"
        assert "openWorldHint" in ann, f"{tool['name']} missing openWorldHint"


def test_propose_and_update_tools_never_read_only(gm_connection):
    """Tools starting with propose_ or update_ are never marked read_only."""
    tools = async_to_sync(server.list_tools)()
    for tool in tools:
        name = getattr(tool, "name", "")
        annotations = getattr(tool, "annotations", None)
        if annotations is None:
            continue
        if name.startswith("propose_") or name.startswith("update_"):
            read_only = getattr(annotations, "read_only_hint", None)
            assert read_only is False, (
                f"Tool {name} is a write tool but has read_only_hint={read_only}"
            )


def test_describe_mcp_agrees_with_annotations(gm_connection):
    """describe_mcp reports read_only from annotations, not from tool name."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    for tool_info in result["tools"]:
        name = tool_info["name"]
        read_only_from_describe = tool_info["read_only"]

        # Find the actual tool from server
        tools = async_to_sync(server.list_tools)()
        server_tool = next((t for t in tools if getattr(t, "name", "") == name), None)
        assert server_tool is not None, f"Tool {name} not found in server"

        annotations = getattr(server_tool, "annotations", None)
        assert annotations is not None, f"Tool {name} has no annotations"
        read_only_from_annotations = bool(getattr(annotations, "read_only_hint", False))

        assert read_only_from_describe == read_only_from_annotations, (
            f"Tool {name}: describe_mcp read_only={read_only_from_describe} "
            f"!= annotations read_only_hint={read_only_from_annotations}"
        )


def test_validate_creates_no_proposed_change(gm_connection, club):
    """validate tool creates no ProposedChange row."""
    ctx = _make_context(gm_connection)

    before_count = ProposedChange.objects.count()

    from agent_access.mcp.tools_validate import validate

    validate(
        ctx,
        kind="downtime_action_create",
        payload={"name": "Test Action", "cost": 1},
    )

    after_count = ProposedChange.objects.count()
    assert after_count == before_count, "validate should not create a ProposedChange"


def test_validate_is_read_only_via_describe(gm_connection):
    """validate tool is reported as read_only by describe_mcp."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    validate_tool = next((t for t in result["tools"] if t["name"] == "validate"), None)
    assert validate_tool is not None, "validate tool not found in describe_mcp"
    assert validate_tool["read_only"] is True, "validate should be read_only"


def test_describe_mcp_is_read_only_via_describe(gm_connection):
    """describe_mcp tool is reported as read_only by describe_mcp."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    describe_tool = next((t for t in result["tools"] if t["name"] == "describe_mcp"), None)
    assert describe_tool is not None, "describe_mcp tool not found in describe_mcp"
    assert describe_tool["read_only"] is True, "describe_mcp should be read_only"


def test_propose_tools_are_write_via_describe(gm_connection):
    """All propose_* tools are reported as write (read_only=false) by describe_mcp."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    for tool_info in result["tools"]:
        name = tool_info["name"]
        if name.startswith("propose_"):
            assert tool_info["read_only"] is False, f"Propose tool {name} should not be read_only"


def test_update_pending_proposal_is_write_via_describe(gm_connection):
    """update_pending_proposal is reported as write (read_only=false) by describe_mcp."""
    ctx = _make_context(gm_connection)
    result = describe_mcp(ctx)

    update_tool = next((t for t in result["tools"] if t["name"] == "update_pending_proposal"), None)
    assert update_tool is not None, "update_pending_proposal tool not found in describe_mcp"
    assert update_tool["read_only"] is False, "update_pending_proposal should not be read_only"
