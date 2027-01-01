"""Every club MCP tool refuses an unknown top-level argument."""

import pytest

from accounts.features import set_feature
from agent_access.mcp.server import server
from agent_access.models import ProposedChange

pytestmark = [pytest.mark.django_db, pytest.mark.story("UPRNUM")]


def test_every_tool_schema_forbids_extra_arguments():
    tools = server._tool_manager.list_tools()
    assert tools
    for tool in tools:
        assert tool.parameters.get("additionalProperties") is False, tool.name


def test_write_tool_refuses_unknown_argument_and_files_nothing(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "propose_item_update", name="Rope", item_id=7)
    text = res["content"][0]["text"]
    assert err
    assert "item_id" in text
    assert "name" in text
    assert "mcp_ctx" not in text
    assert ProposedChange.objects.count() == 0


def test_read_tool_refuses_unknown_argument(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "whoami", bogus=1)
    assert err
    assert "bogus" in res["content"][0]["text"]


def test_two_unknown_arguments_are_listed_sorted(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "whoami", b=1, a=2)
    assert err
    assert "Unknown arguments a, b" in res["content"][0]["text"]


def test_known_arguments_still_work(call, gm_connection):
    _, secret = gm_connection
    err, _ = call(secret, "whoami")
    assert not err


def test_feature_off_refusal_comes_before_unknown_argument(call, gm_connection, club):
    _, secret = gm_connection
    set_feature(club, "goals", False)
    err, res = call(secret, "list_goals", bogus=1)
    text = res["content"][0]["text"]
    assert err
    assert "Unknown argument" not in text
    assert "off" in text.lower()
