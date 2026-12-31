"""Tests for the character option MCP tools (A69, A70)."""

import pytest

from accounts.models import Membership, User
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from agent_access.tokens import create_token
from character_options.models import Species
from character_options.services import seed_default_options

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_secret(club):
    user = User.objects.create_user("co-admin@example.com", password="pw", display_name="CO Admin")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "CO admin")


@pytest.fixture
def gm_secret(gm_connection):
    return gm_connection[1]


def _payload(result):
    return result["structuredContent"]


@pytest.mark.story("A69")
def test_list_all_types_and_paging(call, gm_secret, club):
    seed_default_options(club)
    err, res = call(gm_secret, "list_character_options", limit=2)
    assert not err
    data = _payload(res)
    assert data["limit"] == 2 and len(data["options"]) == 2
    assert data["has_more"] and data["total"] > 2
    assert set(data["options"][0]) == {
        "option_id",
        "option_type",
        "name",
        "is_active",
        "sort_order",
        "edition",
        "is_srd",
        "srd_edited",
        "speed",
        "sizes",
        "speeds",
        "usual_height_min_in",
        "usual_height_max_in",
        "usual_weight_min_lb",
        "usual_weight_max_lb",
    }
    err, res = call(gm_secret, "list_character_options", offset=data["total"] - 1)
    assert not _payload(res)["has_more"]
    types = {
        o["option_type"]
        for o in _payload(call(gm_secret, "list_character_options", limit=100)[1])["options"]
    }
    assert types == {"species", "classes", "backgrounds"}


@pytest.mark.story("A69")
def test_list_one_type_active_only_and_club_scope(call, gm_secret, club, other_club):
    Species.objects.create(club=club, name="Hidden kin", is_active=False)
    Species.objects.create(club=other_club, name="Other club kin")
    _, res = call(gm_secret, "list_character_options", option_type="species", limit=100)
    names = {o["name"] for o in _payload(res)["options"]}
    assert "Hidden kin" in names and "Other club kin" not in names
    _, res = call(
        gm_secret, "list_character_options", option_type="species", active_only=True, limit=100
    )
    assert "Hidden kin" not in {o["name"] for o in _payload(res)["options"]}


@pytest.mark.story("A69")
def test_list_bad_type_refused(call, gm_secret):
    err, res = call(gm_secret, "list_character_options", option_type="races")
    assert err
    assert "species, classes, backgrounds" in res["content"][0]["text"]


@pytest.mark.story("A70")
def test_admin_proposes_approves_and_undoes(call, admin_secret, club, club_admin):
    conn, secret = admin_secret
    err, res = call(secret, "propose_character_option", option_type="species", name="Selkie")
    assert not err
    change = ProposedChange.objects.get(pk=_payload(res)["proposed_change_id"])
    assert change.status == "pending"
    assert not Species.objects.filter(club=club, name="Selkie").exists()
    changes_service.approve(change, club_admin)
    option = Species.objects.get(club=club, name="Selkie")
    err, res = call(
        secret,
        "propose_character_option_update",
        option_type="species",
        option_id=option.pk,
        name="Selkie folk",
        is_active=False,
    )
    assert not err
    change2 = ProposedChange.objects.get(pk=_payload(res)["proposed_change_id"])
    changes_service.approve(change2, club_admin)
    option.refresh_from_db()
    assert option.name == "Selkie folk" and not option.is_active
    changes_service.undo(change2, club_admin)
    option.refresh_from_db()
    assert option.name == "Selkie" and option.is_active


@pytest.mark.story("A70")
def test_gm_only_connection_refused(call, gm_secret):
    err, res = call(gm_secret, "propose_character_option", option_type="species", name="Selkie")
    assert err
    assert "club admin" in res["content"][0]["text"].lower()
    assert not ProposedChange.objects.exists()


@pytest.mark.story("A70")
def test_all_problems_listed_at_once(call, admin_secret, club):
    _, secret = admin_secret
    Species.objects.create(club=club, name="Dup")
    err, res = call(secret, "propose_character_option", option_type="bogus", name="x" * 61)
    assert err
    text = res["content"][0]["text"]
    assert "Option type" in text
    err, res = call(secret, "propose_character_option", option_type="species", name="dup")
    assert err and "already exists" in res["content"][0]["text"]
    err, res = call(secret, "propose_character_option", option_type="species", name="x" * 61)
    assert err and "60" in res["content"][0]["text"]
    err, res = call(
        secret,
        "propose_character_option_update",
        option_type="species",
        option_id=999999,
        name="y" * 61,
    )
    assert err


@pytest.mark.story("A70")
def test_describe_mcp_documents_tools(describe_via_mcp, gm_secret):
    _, index = describe_via_mcp(gm_secret)
    _, data = describe_via_mcp(gm_secret, topic="character_options")
    tools = {t["name"]: t for t in data["tools"]}
    for name in ("propose_character_option", "propose_character_option_update"):
        field = next(f for f in tools[name]["fields"] if f["name"] == "name")
        assert field["limit"] == {"key": "max_option_name", "value": 60}
    assert "list_character_options" in tools
    keys = {k["key"] for k in index["kinds"]}
    assert {"character_option_create", "character_option_update"} <= keys
    assert "60 characters" in data["character_options_rule"]


@pytest.mark.story("U712")
def test_list_returns_is_srd(call, gm_secret, club):
    seed_default_options(club)
    _, res = call(gm_secret, "list_character_options", limit=100)
    marks = {o["name"]: o["is_srd"] for o in _payload(res)["options"]}
    assert marks["Elf"] is True
    assert marks["Aasimar"] is False
