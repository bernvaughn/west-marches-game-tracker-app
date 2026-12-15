"""Agent proposals save traits as comma separated text (U322)."""

import pytest
from django.urls import reverse

from agent_access.change_kinds.base import ChangeInvalid
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.change_kinds.item import validate_traits
from agent_access.mcp.server import AgentContext
from agent_access.mcp.tools_items import propose_item, propose_item_update
from agent_access.models import ProposedChange, ProposedItem
from agent_access.previews import preview_item
from agent_access.services.changes import approve, propose
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U322")]

COMMA = "Weapon, Handaxe"


def _mcp(gm_connection, game_master, club):
    conn, _ = gm_connection
    ctx = AgentContext(connection=conn, user=game_master, club=club)
    mcp_ctx = type("MockMCPCtx", (), {"request_context": type("RC", (), {"request": None})()})()
    return ctx, mcp_ctx


def test_validate_traits_accepts_text_and_list():
    assert validate_traits("Weapon,  Handaxe,") == COMMA
    assert validate_traits(["Weapon", "Handaxe"]) == COMMA
    assert validate_traits("['Weapon', 'Handaxe']") == COMMA
    assert validate_traits(None) == ""


@pytest.mark.parametrize("bad", [5, True, {"a": 1}, ["a", 3]])
def test_validate_traits_refuses_other_types(bad):
    with pytest.raises(ChangeInvalid) as exc:
        validate_traits(bad)
    assert "traits" in exc.value.errors


def test_validate_traits_refuses_too_long():
    with pytest.raises(ChangeInvalid) as exc:
        validate_traits("a" * 5001)
    assert "traits" in exc.value.errors


def test_propose_item_create_list_is_stored_as_text(gm_connection, club, club_admin):
    conn, _ = gm_connection
    change, _ = propose(conn, "item_create", {"name": "Axe", "traits": ["Weapon", "Handaxe"]})
    assert change.payload["traits"] == COMMA
    approve(change, club_admin)
    assert Item.objects.get(club=club, name="Axe").traits == COMMA


def test_propose_refuses_dict_traits(gm_connection):
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid) as exc:
        propose(conn, "item_create", {"name": "Axe", "traits": {"a": 1}})
    assert "traits" in exc.value.errors


def test_item_update_list_is_saved_as_text(gm_connection, club, club_admin):
    conn, _ = gm_connection
    Item.objects.create(club=club, name="Axe")
    change, _ = propose(conn, "item_update", {"name": "Axe", "traits": ["Weapon", "Handaxe"]})
    assert change.payload["traits"] == COMMA
    approve(change, club_admin)
    assert Item.objects.get(club=club, name="Axe").traits == COMMA


def test_bundle_child_list_is_saved_as_text(gm_connection, club, club_admin):
    conn, _ = gm_connection
    children = [
        {
            "temp_id": "$axe",
            "kind": "item_create",
            "payload": {"name": "Axe", "traits": ["Weapon", "Handaxe"]},
        }
    ]
    bundle, _ = propose_bundle_svc(conn, children, name="Axes")
    child = ProposedChange.objects.get(parent=bundle)
    assert child.payload["traits"] == COMMA
    approve(bundle, club_admin)
    assert Item.objects.get(club=club, name="Axe").traits == COMMA


def test_mcp_tools_store_text(gm_connection, game_master, club):
    ctx, mcp_ctx = _mcp(gm_connection, game_master, club)
    result = propose_item(ctx, mcp_ctx, "Axe", traits=["Weapon", "Handaxe"])
    assert ProposedChange.objects.get(pk=result["proposed_change_id"]).payload["traits"] == COMMA
    Item.objects.create(club=club, name="Spear")
    result = propose_item_update(ctx, mcp_ctx, name="Spear", traits=["Weapon", "Handaxe"])
    assert ProposedChange.objects.get(pk=result["proposed_change_id"]).payload["traits"] == COMMA


def test_pending_payload_with_list_is_previewed_and_saved_as_text(
    gm_connection, club, club_admin, login
):
    conn, _ = gm_connection
    change, _ = propose(conn, "item_create", {"name": "Axe"})
    ProposedChange.objects.filter(pk=change.pk).update(
        payload={**change.payload, "traits": ["Weapon", "Handaxe"]}
    )
    change.refresh_from_db()
    assert preview_item(change)[1]["item"].traits == COMMA
    response = login(club_admin).get(
        reverse("agent_access:change_detail", args=[club.slug, change.pk])
    )
    assert response.status_code == 200
    assert "[&#x27;Weapon&#x27;" not in response.content.decode()
    approve(change, club_admin)
    assert Item.objects.get(club=club, name="Axe").traits == COMMA


def test_proposed_item_form_shows_and_saves_text(gm_connection, club, club_admin, login):
    conn, _ = gm_connection
    p = ProposedItem.objects.create(
        club=club, connection=conn, name="Axe", traits="['Weapon', 'Handaxe']"
    )
    client = login(club_admin)
    page = client.get(reverse("agent_access:proposed_item_detail", args=[club.slug, p.pk]))
    assert COMMA in page.content.decode()
    client.post(
        reverse("agent_access:proposed_item_approve", args=[club.slug, p.pk]),
        {"name": "Axe", "traits": "['Weapon', 'Handaxe']"},
    )
    assert Item.objects.get(club=club, name="Axe").traits == COMMA
