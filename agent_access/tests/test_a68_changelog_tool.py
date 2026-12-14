"""Agents read the changelog over MCP (story A68)."""

import json

import pytest
from django.test import override_settings

from agent_access.mcp import tools_changelog
from agent_access.mcp.limits import MAX_LIMIT
from agent_access.mcp.server import TOOL_FEATURES, ToolError
from agent_access.mcp.tools_changelog import list_changelog
from core.changelog import load_changelog

pytestmark = [pytest.mark.story("A68"), pytest.mark.django_db]

KEYS = {"version", "date", "summary", "audience", "stories", "agent_tools", "agent_fields"}
ALL_NINE = (
    "shops",
    "quests",
    "downtime",
    "map",
    "sessions",
    "stats",
    "pets",
    "graveyard",
)


def put_entry(root, slug, body):
    path = root / "entries" / f"{slug}.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


@pytest.fixture
def changelog(tmp_path, monkeypatch):
    put_entry(tmp_path, "new-one", 'summary = "Unreleased thing."\naudience = "gm"\n')
    put_entry(
        tmp_path,
        "old-one",
        'summary = "Stamped thing."\nstories = ["A68"]\n'
        'agent_tools = ["list_changelog"]\nagent_fields = ["whoami.app_version"]\n',
    )
    (tmp_path / "past_releases.toml").write_text(
        '[[release]]\nversion = "v1.0.0"\ndate = 2026-01-02\n'
        '[[release.entries]]\nsummary = "Oldest thing."\n'
    )
    (tmp_path / "stamped.json").write_text(
        json.dumps(
            {
                "tag": "x",
                "releases": [{"version": "v1.8.0", "date": "2026-02-01", "entries": ["old-one"]}],
            }
        )
    )
    monkeypatch.setattr(tools_changelog, "load_changelog", lambda: load_changelog(tmp_path))
    return tmp_path


def test_flat_newest_first_unreleased_on_top(changelog):
    data = list_changelog(None)
    entries = data["entries"]
    assert [e["summary"] for e in entries] == [
        "Unreleased thing.",
        "Stamped thing.",
        "Oldest thing.",
    ]
    assert all(set(e) == KEYS for e in entries)
    assert entries[0]["version"] is None and entries[0]["date"] is None
    assert entries[1]["version"] == "v1.8.0" and entries[1]["date"] == "2026-02-01"
    assert entries[1]["agent_tools"] == ["list_changelog"]
    assert data["total"] == 3 and data["has_more"] is False


def test_since_keeps_newer_and_unreleased(changelog):
    data = list_changelog(None, since="v1.0.0")
    assert [e["summary"] for e in data["entries"]] == ["Unreleased thing.", "Stamped thing."]
    assert data["since"] == "v1.0.0"


@pytest.mark.parametrize("bad", ["1.7", "latest"])
def test_bad_since_is_refused(changelog, bad):
    with pytest.raises(ToolError, match="v1.7.0"):
        list_changelog(None, since=bad)


def test_paging(changelog):
    data = list_changelog(None, limit=1, offset=1)
    assert [e["summary"] for e in data["entries"]] == ["Stamped thing."]
    assert (data["total"], data["has_more"], data["offset"], data["limit"]) == (3, True, 1, 1)
    assert list_changelog(None, limit=500)["limit"] == MAX_LIMIT


def test_app_version_follows_settings(changelog):
    with override_settings(APP_VERSION="v9.9.9"):
        assert list_changelog(None)["app_version"] == "v9.9.9"
    with override_settings(APP_VERSION=""):
        assert list_changelog(None)["app_version"] is None


def test_broken_entry_gives_tool_error(changelog):
    put_entry(changelog, "bad", 'audience = "gm"\n')
    with pytest.raises(ToolError, match="cannot be read"):
        list_changelog(None)


def test_real_changelog_loads_through_the_tool():
    data = list_changelog(None, limit=100)
    assert any("list_changelog" in e["agent_tools"] for e in data["entries"])


def test_over_http_read_only_no_feature_no_club_data(
    changelog, mcp_raw, call, gm_connection, club, club_features_off
):
    connection, secret = gm_connection
    club_features_off(club, *ALL_NINE)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    tools = mcp_raw(secret, body).json()["result"]["tools"]
    tool = next(t for t in tools if t["name"] == "list_changelog")
    assert tool["annotations"]["readOnlyHint"] is True
    assert TOOL_FEATURES["list_changelog"] is None
    is_error, result = call(secret, "list_changelog")
    assert not is_error
    assert result["structuredContent"]["total"] == 3
    text = json.dumps(result)
    assert club.name not in text and club.slug not in text


def test_whoami_and_describe_name_the_changelog(mcp, mcp_raw, gm_connection):
    _, secret = gm_connection
    with override_settings(APP_VERSION="v2.0.0"):
        _, who = mcp(secret, "whoami")
        _, described = mcp(secret, "describe_mcp")
    who = who["structuredContent"]
    assert who["app_version"] == "v2.0.0"
    assert who["changelog_tool"] == "list_changelog"
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    names = {t["name"] for t in mcp_raw(secret, body).json()["result"]["tools"]}
    assert who["changelog_tool"] in names
    described = described["structuredContent"]
    assert described["app_version"] == "v2.0.0"
    assert "list_changelog" in described["changelog_rule"]
