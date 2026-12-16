"""Contract tests for enchantment describe_mcp, field help and limits (A58, A30)."""

import pytest
from asgiref.sync import async_to_sync

from agent_access.change_kinds import all_kinds, bundle
from agent_access.field_help import field_help, field_label, field_unit
from agent_access.mcp.limits import (
    COIN_UNIT_SENTENCE,
    ENCHANTMENT_KIND_TOOLS,
    ENCHANTMENT_READ_TOOLS,
    MAX_CHOICE_LABEL,
    MAX_ENCHANTMENT_LINES,
    PLAYER_ENCHANTING_RULE,
)
from agent_access.mcp.server import server

pytestmark = [
    pytest.mark.story("A58"),
    pytest.mark.story("A30"),
    pytest.mark.django_db,
]


class _FakeCtx:
    def __init__(self, club):
        self.club = club


def _describe(club, **kwargs):
    from agent_access.mcp.tools_describe import describe_mcp

    return describe_mcp(_FakeCtx(club), **kwargs)


def _tools():
    return {getattr(t, "name", ""): t for t in async_to_sync(server.list_tools)()}


def test_kind_map_matches_registry_tools_and_bundle():
    keys = {k.key for k in all_kinds()}
    tools = _tools()
    flat = {kind: key for key, kind, _prefix in bundle._ENCHANTMENT_FLAT}
    for kind, (tool, bundle_key) in ENCHANTMENT_KIND_TOOLS.items():
        assert kind in keys
        assert tool in tools
        assert flat[kind] == bundle_key
    for tool in ENCHANTMENT_READ_TOOLS:
        assert tool in tools


def test_describe_has_enchantments_block(club):
    block = _describe(club, topic="enchantments")["enchantments"]
    assert {k["key"] for k in block["kinds"]} == set(ENCHANTMENT_KIND_TOOLS)
    for entry in block["kinds"]:
        tool, bundle_key = ENCHANTMENT_KIND_TOOLS[entry["key"]]
        assert entry["tool"] == tool
        assert entry["bundle_key"] == bundle_key
        assert entry["fields"]
    assert block["read_tools"] == list(ENCHANTMENT_READ_TOOLS)
    assert block["bundle_order"] == list(bundle.FLAT_KEYS)
    assert "enchantment" in block["temp_id_families"]
    assert block["coin_rule"] == COIN_UNIT_SENTENCE
    assert block["player_enchanting_rule"] == PLAYER_ENCHANTING_RULE
    assert "propose_tag" in block["tag_rule"]
    assert block["limits"]["max_choice_label"] == MAX_CHOICE_LABEL
    assert block["limits"]["max_enchantment_lines"] == MAX_ENCHANTMENT_LINES


def test_limits_units_and_field_annotations(club):
    result = _describe(club)
    assert result["limits"]["max_choice_label"] == MAX_CHOICE_LABEL
    assert result["limits"]["max_enchantment_lines"] == MAX_ENCHANTMENT_LINES
    assert result["units"]["flat_cp"] == "copper"
    enchantment_tool = _describe(club, tool="propose_enchantment")["tool"]
    fields = {f["name"]: f for f in enchantment_tool["fields"]}
    assert fields["choice_label"]["limit"] == {"key": "max_choice_label", "value": MAX_CHOICE_LABEL}
    assert fields["name_pattern"]["limit"]["key"] == "max_name"
    stock_tool = _describe(club, tool="propose_shop_stock")["tool"]
    lines = {f["name"]: f for f in stock_tool["fields"]}["enchantment_lines"]
    assert lines["limit"]["value"] == MAX_ENCHANTMENT_LINES


def test_bundle_rule_names_enchantment_keys(club):
    rule = _describe(club, topic="bundles")["bundle_rule"]
    for _kind, (_tool, key) in ENCHANTMENT_KIND_TOOLS.items():
        assert key in rule


def test_shops_off_keeps_block_and_empties_shop_rule(club):
    from accounts.features import set_feature

    set_feature(club, "shops", False)
    block = _describe(club, topic="enchantments")["enchantments"]
    assert block["kinds"]
    assert block["shop_rule"] == ""
    set_feature(club, "shops", True)
    assert _describe(club, topic="enchantments")["enchantments"]["shop_rule"]


def test_every_new_field_has_label_and_help():
    tools = _tools()
    names = [t for t, _b in ENCHANTMENT_KIND_TOOLS.values()]
    keys: set[str] = set()
    for name in names:
        keys |= set(tools[name].input_schema.get("properties", {}))
    keys -= {"note", "idempotency_key", "rarity", "description", "gm_details"}
    keys |= {"tags", "enchantment_lines", "enchantment_choice", "base_item_id", "flat_cp"}
    for key in keys:
        assert field_label(key) != key, f"{key} has no label"
        assert field_help(key), f"{key} has no help"
    assert field_label("tags") == "Tags"
    assert field_unit("flat_cp") == "cp"


@pytest.mark.story("A73")
def test_propose_tools_have_no_traits():
    tools = _tools()
    for name in ("propose_enchantment", "propose_enchantment_update"):
        props = tools[name].input_schema.get("properties", {})
        assert "traits" not in props
        assert "tags_added" in props
