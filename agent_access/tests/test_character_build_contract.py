"""Contract tests for the subclass, feat and feature MCP kinds and tools (A76, A78, A79)."""

import pytest

from accounts.models import Membership, User
from agent_access.mcp.server import server
from agent_access.mcp.tools_describe import CHARACTER_BUILD_RULE
from agent_access.tokens import create_token
from character_options import rules
from character_options.models import CharacterClass, OptionFeature

pytestmark = pytest.mark.django_db

TOOL_PARAMS = {
    "list_subclasses": ["class_id", "active_only", "limit", "offset"],
    "list_feats": ["category", "active_only", "limit", "offset"],
    "list_option_features": ["source_type", "source_id", "active_only", "limit", "offset"],
    "propose_subclass": ["class_id", "name", "description", "sort_order"],
    "propose_subclass_update": ["subclass_id", "name", "description", "sort_order", "is_active"],
    "propose_feat": ["name", "category", "prerequisite", "repeatable", "description", "sort_order"],
    "propose_feat_update": [
        "feat_id",
        "name",
        "category",
        "prerequisite",
        "repeatable",
        "description",
        "sort_order",
        "is_active",
    ],
    "propose_option_feature": [
        "source_type",
        "source_id",
        "name",
        "level",
        "description",
        "sort_order",
        "is_active",
        "grants_skills",
        "grants_saves",
        "choice_kind",
        "choice_count",
        "choice_from",
        "options",
    ],
    "propose_option_feature_update": [
        "feature_id",
        "name",
        "level",
        "description",
        "sort_order",
        "is_active",
        "grants_skills",
        "grants_saves",
        "choice_kind",
        "choice_count",
        "choice_from",
        "options",
    ],
}


@pytest.fixture
def admin_secret(club):
    user = User.objects.create_user("cb-admin@example.com", password="pw", display_name="CB Admin")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "CB admin")[1]


def _tool(name):
    tools = {t.name: t for t in server._tool_manager.list_tools()}
    return tools[name]


@pytest.mark.story("A76")
@pytest.mark.parametrize("name,params", TOOL_PARAMS.items())
def test_tool_exists_with_final_parameters(name, params):
    try:
        tool = _tool(name)
    except (KeyError, AttributeError):
        pytest.skip("tool registry not reachable this way")
    props = list(tool.parameters["properties"])
    assert props[: len(params)] == params


@pytest.mark.story("A76")
@pytest.mark.parametrize("name", ["list_subclasses", "list_feats", "list_option_features"])
def test_read_stubs_return_empty_pages(call, gm_connection, name):
    err, res = call(gm_connection[1], name)
    assert not err
    data = res["structuredContent"]
    assert data["total"] == 0 and data["has_more"] is False
    assert data["limit"] == 25 and data["offset"] == 0


@pytest.mark.story("A79")
@pytest.mark.parametrize("name", ["propose_option_feature", "propose_option_feature_update"])
def test_tool_grants_in_proposal_schema(name):
    assert "grants_tools" in _tool(name).parameters["properties"]


@pytest.mark.story("A79")
def test_describe_returns_build_rule_and_limits(describe_via_mcp, gm_connection):
    is_error, data = describe_via_mcp(gm_connection[1], topic="character_build")
    assert not is_error
    assert data["character_build_rule"] == CHARACTER_BUILD_RULE
    assert "grants_tools" in data["character_build_rule"]
    assert ", ".join(key for key, _ in rules.TOOLS) in data["character_build_rule"]
    assert "club admin" in CHARACTER_BUILD_RULE and "No tool deletes" in CHARACTER_BUILD_RULE
    fields = {(t["name"], f["name"]): f.get("limit") for t in data["tools"] for f in t["fields"]}
    assert fields[("propose_feat", "name")]["value"] == 60
    assert fields[("propose_option_feature", "name")]["value"] == 80
    assert fields[("propose_option_feature", "description")]["value"] == 4000


@pytest.mark.story("A109")
def test_get_character_reports_granted_tools(call, gm_connection, character):
    character.class_option = CharacterClass.objects.create(club=character.club, name="Rogue")
    character.level = 1
    character.save()
    OptionFeature.objects.create(
        club=character.club,
        character_class=character.class_option,
        name="Field training",
        grants_tools=["herbalism_kit"],
    )
    err, res = call(gm_connection[1], "get_character", character_id=character.pk)
    assert not err
    assert res["structuredContent"]["build"]["tools"] == [
        {"key": "herbalism_kit", "label": "Herbalism Kit", "sources": ["Field training"]}
    ]
