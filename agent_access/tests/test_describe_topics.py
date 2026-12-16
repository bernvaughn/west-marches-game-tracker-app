"""describe_mcp accepts topic and tool (stories A85, A86)."""

import json

import pytest
from asgiref.sync import async_to_sync

from accounts.features import set_feature
from agent_access.mcp.server import TOOL_FEATURES, server
from agent_access.mcp.tools_describe import INDEX_KEYS, TOPICS, describe_all, describe_index

pytestmark = [pytest.mark.django_db]

TOPIC_LIMIT = 25_000
INDEX_LIMIT = 15_000


def _size(data):
    return len(json.dumps(data, separators=(",", ":")))


@pytest.fixture
def ctx(club):
    class Ctx:
        pass

    c = Ctx()
    c.club = club
    return c


@pytest.mark.story("A85")
def test_topics_cover_registered_tools_once():
    registered = {t.name for t in async_to_sync(server.list_tools)()}
    listed = [n for spec in TOPICS.values() for n in spec[2]]
    assert len(listed) == len(set(listed))
    assert set(listed) == registered


@pytest.mark.story("A85")
def test_topic_features_match_tool_features():
    for spec in TOPICS.values():
        for name in spec[2]:
            assert TOOL_FEATURES.get(name) == spec[1], name


@pytest.mark.story("A85")
def test_sizes_under_target(ctx):
    assert _size(describe_index(ctx)) < INDEX_LIMIT
    full = describe_all(ctx)
    keys = set(INDEX_KEYS)
    for spec in TOPICS.values():
        keys |= set(spec[3])
    assert keys == set(full) - {"tools"}


@pytest.mark.story("A86")
def test_every_topic_under_limit_and_keys_equal(describe_via_mcp, gm_connection, ctx):
    _, secret = gm_connection
    full = describe_all(ctx)
    for name, spec in TOPICS.items():
        err, data = describe_via_mcp(secret, topic=name)
        assert not err
        assert _size(data) < TOPIC_LIMIT, name
        assert data["topic"] == name
        assert [t["name"] for t in data["tools"]] == list(spec[2])
        for key in spec[3]:
            assert data[key] == full[key]


@pytest.mark.story("A86")
def test_tool_entry_equals_describe_all(describe_via_mcp, gm_connection, ctx):
    _, secret = gm_connection
    for entry in describe_all(ctx)["tools"]:
        err, data = describe_via_mcp(secret, tool=entry["name"])
        assert not err
        assert data["tool"] == entry


@pytest.mark.story("A86")
def test_topic_tool_has_summary_only(describe_via_mcp, gm_connection):
    _, secret = gm_connection
    _, data = describe_via_mcp(secret, topic="items")
    _, full = describe_via_mcp(secret, tool="search_items")
    short = next(t for t in data["tools"] if t["name"] == "search_items")
    assert short["description"] in full["tool"]["description"]
    assert "\n\n" not in short["description"]


@pytest.mark.story("A86")
def test_alias_and_errors(describe_via_mcp, gm_connection):
    _, secret = gm_connection
    err, data = describe_via_mcp(secret, topic=" Starting Equipment ")
    assert not err and data["topic"] == "starting_equipment"
    err, res = describe_via_mcp(secret, topic="nope")
    assert err and "items" in res["content"][0]["text"]
    err, res = describe_via_mcp(secret, tool="nope")
    assert err and "search_items" in res["content"][0]["text"]
    err, res = describe_via_mcp(secret, topic="items", tool="search_items")
    assert err and "not both" in res["content"][0]["text"]


@pytest.mark.story("A86")
def test_feature_off_hidden(describe_via_mcp, gm_connection, club):
    _, secret = gm_connection
    set_feature(club, "shops", False)
    err, res = describe_via_mcp(secret, topic="shops")
    assert err and "turned off" in res["content"][0]["text"]
    assert "shops," not in res["content"][0]["text"].split("Valid topics:")[1]
    err, res = describe_via_mcp(secret, tool="list_shops")
    assert err and "turned off" in res["content"][0]["text"]
    ctx = type("C", (), {"club": club})()
    names = [t["name"] for t in describe_index(ctx)["topics"]]
    assert "shops" not in names


@pytest.mark.story("A85")
def test_no_argument_call_returns_index(ctx):
    from agent_access.mcp.tools_describe import describe_mcp

    assert describe_mcp(ctx) == describe_index(ctx)
    assert _size(describe_mcp(ctx)) < INDEX_LIMIT


@pytest.mark.story("A87")
def test_describe_mcp_sends_one_compact_text_block(call, mcp_raw, gm_connection):
    from agent_access.tests.conftest import H

    _, secret = gm_connection
    listing = mcp_raw(
        secret, {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, headers=H
    ).json()["result"]["tools"]
    entry = next(t for t in listing if t["name"] == "describe_mcp")
    assert "outputSchema" not in entry

    is_error, result = call(secret, "describe_mcp")
    assert not is_error
    assert "structuredContent" not in result
    assert len(result["content"]) == 1
    text = result["content"][0]["text"]
    assert "\n" not in text
    assert len(text) < INDEX_LIMIT
    assert text == json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False)
