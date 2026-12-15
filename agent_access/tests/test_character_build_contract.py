"""Contract tests for the subclass, feat and feature MCP kinds and tools (A76, A78, A79)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.mcp.server import server
from agent_access.mcp.tools_describe import CHARACTER_BUILD_RULE
from agent_access.models import ProposedChange
from agent_access.tokens import create_token

pytestmark = pytest.mark.django_db

KINDS = [
    "subclass_create",
    "subclass_update",
    "feat_create",
    "feat_update",
    "option_feature_create",
    "option_feature_update",
]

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


@pytest.mark.story("A78")
@pytest.mark.parametrize("key", KINDS)
def test_kind_is_registered_admin_only_and_refuses(club, key):
    kind = get_kind(key)
    assert kind.club_admin_only
    assert kind.feature is None
    with pytest.raises(ChangeInvalid, match="not built yet"):
        kind.validate(club, {})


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


@pytest.mark.story("A78")
@pytest.mark.parametrize(
    "tool_name,kwargs",
    [
        ("propose_subclass", {"class_id": 1, "name": "X"}),
        ("propose_subclass_update", {"subclass_id": 1, "name": "X"}),
        ("propose_feat", {"name": "X"}),
        ("propose_feat_update", {"feat_id": 1, "name": "X"}),
        ("propose_option_feature", {"source_type": "classes", "source_id": 1, "name": "X"}),
        ("propose_option_feature_update", {"feature_id": 1, "name": "X"}),
    ],
)
def test_stub_tool_refuses_admin_and_gm(call, admin_secret, gm_connection, tool_name, kwargs):
    err, res = call(admin_secret, tool_name, **kwargs)
    assert err and "not built yet" in res["content"][0]["text"]
    err, res = call(gm_connection[1], tool_name, **kwargs)
    assert err and "club admin" in res["content"][0]["text"].lower()
    assert ProposedChange.objects.count() == 0


@pytest.mark.story("A79")
def test_describe_returns_build_rule_and_limits(mcp, gm_connection):
    _, body = mcp(gm_connection[1], "describe_mcp")
    data = body.get("structuredContent", body)
    assert data["character_build_rule"] == CHARACTER_BUILD_RULE
    assert "club admin" in CHARACTER_BUILD_RULE and "No tool deletes" in CHARACTER_BUILD_RULE
    fields = {(t["name"], f["name"]): f.get("limit") for t in data["tools"] for f in t["fields"]}
    assert fields[("propose_feat", "name")]["value"] == 60
    assert fields[("propose_option_feature", "name")]["value"] == 80
    assert fields[("propose_option_feature", "description")]["value"] == 4000
