"""Exercise feature formulas through the MCP endpoint (A107)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tests.conftest import H
from agent_access.tokens import create_token
from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.django_db, pytest.mark.story("A107")]

FORMULAS = [{"name": " Temp HP ", "per_level": 3}, {"name": "Max CR", "per_level": 1, "divisor": 3}]
NORMALIZED = [
    {"name": "Temp HP", "per_level": 3, "divisor": 1, "ability": ""},
    {"name": "Max CR", "per_level": 1, "divisor": 3, "ability": ""},
]
SUMMARY = "Temp HP: 3 × level; Max CR: level ÷ 3 (round down)"
CLASHING_TABLE = {"columns": ["temp hp"], "rows": [{"level": 3, "values": ["9"]}]}


@pytest.fixture
def admin_pair(club):
    user = User.objects.create_user("formulas-admin@example.com", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True, is_game_master=True)
    return create_token(user, club, "Formula agent")


@pytest.fixture
def druid(club):
    return CharacterClass.objects.create(club=club, name="Druid")


def _approve_latest(admin_pair):
    change = ProposedChange.objects.latest("pk")
    return changes.approve(change, admin_pair[0].user)


def _formula_diff(change):
    row = next(r for r in get_kind(change.kind).diff(change) if r.label == "Formulas")
    return row.before, row.after


def test_create_and_read_moon_druid_formulas(call, describe_via_mcp, admin_pair, druid):
    secret = admin_pair[1]
    err, result = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=druid.pk,
        name="Circle Forms",
        formulas=FORMULAS,
    )
    assert not err, result
    change = ProposedChange.objects.get()
    assert change.payload["formulas"] == NORMALIZED
    assert _formula_diff(change) == ("—", SUMMARY)
    _approve_latest(admin_pair)
    assert OptionFeature.objects.get(name="Circle Forms").formulas == NORMALIZED
    err, result = call(secret, "list_option_features")
    assert not err, result
    assert result["structuredContent"]["features"][0]["formulas"] == NORMALIZED
    err, result = describe_via_mcp(secret, topic="character_build")
    assert not err, result
    assert "list_option_features returns formulas" in result["character_build_rule"]


def test_update_formulas_and_keep_them_when_omitted(call, admin_pair, druid):
    feature = OptionFeature.objects.create(club=druid.club, character_class=druid, name="Forms")
    secret = admin_pair[1]
    err, result = call(
        secret, "propose_option_feature_update", feature_id=feature.pk, formulas=FORMULAS
    )
    assert not err, result
    assert _formula_diff(ProposedChange.objects.get()) == ("None", SUMMARY)
    update = _approve_latest(admin_pair)
    feature.refresh_from_db()
    assert feature.formulas == NORMALIZED
    changes.undo(update, admin_pair[0].user)
    feature.refresh_from_db()
    assert feature.formulas == []

    feature.formulas = NORMALIZED
    feature.save(update_fields=["formulas"])
    err, result = call(secret, "propose_option_feature_update", feature_id=feature.pk, level=3)
    assert not err, result
    pending = ProposedChange.objects.latest("pk")
    assert "formulas" not in pending.payload
    # A proposal made before formulas existed can still apply and undo.
    del pending.before["formulas"]
    pending.save(update_fields=["before"])
    applied = _approve_latest(admin_pair)
    feature.refresh_from_db()
    assert (feature.level, feature.formulas) == (3, NORMALIZED)
    del applied.applied["formulas"]
    applied.save(update_fields=["applied"])
    changes.undo(applied, admin_pair[0].user)
    feature.refresh_from_db()
    assert (feature.level, feature.formulas) == (1, NORMALIZED)


def test_subclass_applies_nested_formulas(call, admin_pair, druid):
    err, result = call(
        admin_pair[1],
        "propose_subclass",
        class_id=druid.pk,
        name="Circle of the Moon",
        features=[{"name": "Circle Forms", "level": 3, "formulas": FORMULAS}],
    )
    assert not err, result
    _approve_latest(admin_pair)
    assert OptionFeature.objects.get(subclass__name="Circle of the Moon").formulas == NORMALIZED


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"formulas": {}, "description": "invalid"}, "list"),
        ({"formulas": [{"name": "Ward", "per_level": 2, "extra": 1}]}, "only name, per_level"),
        ({"level_table": CLASHING_TABLE}, "must differ from the level table columns"),
    ],
)
def test_invalid_formula_updates_make_no_change(call, admin_pair, druid, values, message):
    feature = OptionFeature.objects.create(
        club=druid.club,
        character_class=druid,
        name="Forms",
        formulas=NORMALIZED,
    )
    err, result = call(
        admin_pair[1],
        "propose_option_feature_update",
        feature_id=feature.pk,
        **values,
    )
    assert err and message in result["content"][0]["text"]
    assert not ProposedChange.objects.exists()
    feature.refresh_from_db()
    assert (feature.formulas, feature.level_table, feature.description) == (NORMALIZED, {}, "")


def test_proposal_tools_expose_optional_formula_object_lists(mcp_raw, admin_pair):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    result = mcp_raw(admin_pair[1], body, headers=H).json()["result"]
    schemas = {tool["name"]: tool["inputSchema"] for tool in result["tools"]}
    for name in ("propose_option_feature", "propose_option_feature_update"):
        schema = schemas[name]
        assert "formulas" not in schema.get("required", [])
        variants = {part["type"]: part for part in schema["properties"]["formulas"]["anyOf"]}
        assert set(variants) == {"array", "null"}
        assert variants["array"]["items"]["type"] == "object"
