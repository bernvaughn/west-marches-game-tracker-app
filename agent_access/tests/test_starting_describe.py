"""Contract for starting equipment discovery and proposal field help."""

from types import SimpleNamespace

import pytest
from asgiref.sync import async_to_sync

from agent_access.change_kinds import all_kinds
from agent_access.field_help import field_help, field_label
from agent_access.mcp.limits import COIN_UNIT_SENTENCE, STARTING_KIND_TOOLS, STARTING_READ_TOOL
from agent_access.mcp.server import server
from agent_access.mcp.tools_describe import describe_mcp


@pytest.fixture
def description(club):
    return describe_mcp(SimpleNamespace(club=club))


@pytest.mark.story("A30")
@pytest.mark.django_db
def test_describe_starting_equipment_tables(description):
    tables = description["starting_equipment_tables"]
    kinds = {kind.key: kind.label for kind in all_kinds() if kind.key.startswith("starting_")}
    assert len(kinds) >= 8
    assert set(STARTING_KIND_TOOLS) == set(kinds)
    assert {kind["key"]: kind["label"] for kind in tables["kinds"]} == kinds
    assert {kind["key"]: kind["tool"] for kind in tables["kinds"]} == STARTING_KIND_TOOLS

    assert tables["limits"] == {
        "max_starting_lines": 50,
        "max_line_quantity": 99,
        "max_choice_group": 50,
        "starting_level_min": 2,
        "starting_level_max": 20,
    }
    assert tables["limits"].items() <= description["limits"].items()
    assert (
        tables["magic_bands"]
        == description["allowed_values"]["magic_bands"]
        == [
            {"min_level": 2, "max_level": 4},
            {"min_level": 5, "max_level": 10},
            {"min_level": 11, "max_level": 16},
            {"min_level": 17, "max_level": 20},
        ]
    )
    assert "Class entries cover levels 1 to 20." in description["starting_tables_rule"]
    assert tables["coin_rule"] == COIN_UNIT_SENTENCE
    assert description["starting_tables_rule"].endswith(COIN_UNIT_SENTENCE)


@pytest.mark.story("A51")
@pytest.mark.django_db
def test_starting_tools_have_descriptions_and_field_help(description):
    registered = {tool.name for tool in async_to_sync(server.list_tools)()}
    described = {tool["name"]: tool for tool in description["tools"]}
    starting_tools = {name for name in registered if name.startswith("propose_starting_")}
    assert starting_tools == set(STARTING_KIND_TOOLS.values())

    tables = description["starting_equipment_tables"]
    assert tables["read_tool"] == STARTING_READ_TOOL == "list_starting_equipment"
    assert tables["read_tool_available"] == (STARTING_READ_TOOL in registered)
    if STARTING_READ_TOOL in registered:
        assert described[STARTING_READ_TOOL]["read_only"]
        starting_tools.add(STARTING_READ_TOOL)

    for name in starting_tools:
        tool = described[name]
        assert tool["description"].strip(), name
        for field in tool["fields"]:
            key = field["name"]
            assert field_label(key).strip() and field_label(key) != key, (name, key)
            assert field_help(key).strip(), (name, key)
            if key == "coins_cp":
                assert "copper" in tool["description"].lower(), name


@pytest.mark.story("A51")
@pytest.mark.django_db
def test_starting_payload_fields_have_help(description):
    template_fields = {"template_id", "template_name", "active_template_id"}
    level_fields = {"min_level", "max_level"}
    payload_fields = {
        "starting_class_entry": level_fields | {"entry_id", "class_name", "coins_cp", "lines"},
        "starting_class_entry_remove": level_fields | {"entry_id", "class_name"},
        "starting_background_entry": {"background", "coins_cp", "lines"},
        "starting_background_entry_remove": {"entry_id", "background"},
        "starting_level_grant": level_fields | {"coins_cp", "coin_bag_item_id"},
        "starting_level_remove": level_fields,
        "starting_magic_entitlement": level_fields | {"rarities"},
        "starting_magic_remove": level_fields,
    }
    nested_fields = {
        "lines": {"item_id", "item_ref", "quantity", "choice_group"},
        "rarities": {"rarity", "count"},
    }
    for kind in description["starting_equipment_tables"]["kinds"]:
        fields = template_fields | payload_fields[kind["key"]]
        assert set(kind["fields"]) == fields, kind["key"]
        for key in fields | set().union(*(nested_fields.get(key, set()) for key in fields)):
            assert field_label(key).strip() and field_label(key) != key, (kind["key"], key)
            assert field_help(key).strip(), (kind["key"], key)
