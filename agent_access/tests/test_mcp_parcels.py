"""U2376: connector tools for loot parcels."""

import pytest
from django.urls import reverse

from agent_access.mcp import tools_parcels
from agent_access.mcp.server import AgentContext, ToolError, server
from agent_access.models import ProposedChange
from agent_access.tokens import create_token
from ledger.models import LootParcel, LootParcelLine
from map.models import HexMap, Location

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2376")]


def _ctx(user, club):
    conn = create_token(user, club, "Agent")[0]
    return AgentContext(connection=conn, user=user, club=club)


TOOLS = {
    "list_parcels": {},
    "propose_parcel": {"name": "Vault", "coins": 5},
    "propose_parcel_update": {"parcel_id": 1, "coins": 5},
    "propose_parcel_placement": {"parcel_id": 1, "location_id": 1},
}


@pytest.fixture
def tower(club):
    tile = HexMap.objects.create(club=club, name="Hills").tiles.first()
    return Location.objects.create(tile=tile, name="Tower")


@pytest.fixture
def parcel(club, item):
    parcel = LootParcel.objects.create(club=club, name="Cache", coins=50, kind="shared")
    LootParcelLine.objects.create(parcel=parcel, item=item, quantity=2)
    return parcel


def test_list_parcels_fields(gm_connection, call, parcel, item, tower):
    parcel.location = tower
    parcel.save()
    err, res = call(gm_connection[1], "list_parcels")
    assert not err
    data = res["structuredContent"]
    assert data["total"] == 1
    row = data["parcels"][0]
    assert row["name"] == "Cache"
    assert row["kind"] == {"key": "shared", "label": LootParcel.Kind.SHARED.label}
    assert row["given_out"] is False and row["one_time"] is False
    assert row["location"]["name"] == "Tower" and row["location"]["map_name"] == "Hills"
    assert row["lines"] == [{"item_id": item.pk, "item_name": item.name, "quantity": 2}]
    assert row["total_value_cp"] == 50 + 2 * item.value_cp


def test_list_parcels_filters(gm_connection, call, club, parcel, tower):
    other = LootParcel.objects.create(club=club, name="Other", coins=1, location=tower)
    _, res = call(gm_connection[1], "list_parcels", location_id=tower.pk)
    assert [p["id"] for p in res["structuredContent"]["parcels"]] == [other.pk]
    _, res = call(gm_connection[1], "list_parcels", given_out=True)
    assert res["structuredContent"]["total"] == 0
    _, res = call(gm_connection[1], "list_parcels", given_out=False)
    assert res["structuredContent"]["total"] == 2


@pytest.mark.parametrize("tool", TOOLS)
def test_player_is_refused(tool, player, club):
    ctx = _ctx(player, club)
    with pytest.raises(ToolError, match="Only a GM's or club admin's connection"):
        getattr(tools_parcels, tool)(
            ctx, *([None] if tool != "list_parcels" else []), **TOOLS[tool]
        )
    assert not LootParcel.objects.exists()
    assert not ProposedChange.objects.exists()


@pytest.mark.parametrize("role", ["game_master", "club_admin"])
def test_gm_and_admin_are_allowed(role, request, club):
    ctx = _ctx(request.getfixturevalue(role), club)
    assert tools_parcels.list_parcels(ctx)["total"] == 0


def test_shared_one_time_placed_parcel_is_approved(
    gm_connection, call, club, game_master, login, tower, item
):
    err, res = call(
        gm_connection[1],
        "propose_parcel",
        name="Vault",
        kind="shared",
        one_time=True,
        coins=100,
        lines=[{"item_id": item.pk, "quantity": 1}],
        location_id=tower.pk,
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True and data["kind"] == "parcel_create"
    assert not LootParcel.objects.exists()
    gm_client = login(game_master)
    approve = reverse("agent_access:change_approve", args=[club.slug, data["proposed_change_id"]])
    change = ProposedChange.objects.get(pk=data["proposed_change_id"])
    assert gm_client.post(approve, {"revision": change.revision}).status_code == 302
    parcel = LootParcel.objects.get(name="Vault")
    assert (parcel.kind, parcel.one_time, parcel.location) == ("shared", True, tower)
    assert parcel.lines.get().quantity == 1


def test_update_and_placement_share_a_slot(gm_connection, call, parcel, tower):
    secret = gm_connection[1]
    err, res = call(secret, "propose_parcel_update", parcel_id=parcel.pk, coins=70)
    assert not err
    first = res["structuredContent"]
    assert first["created"] is True and first["kind"] == "parcel_update"
    _, again = call(secret, "propose_parcel_placement", parcel_id=parcel.pk, location_id=tower.pk)
    assert again["structuredContent"]["created"] is False
    assert again["structuredContent"]["proposed_change_id"] == first["proposed_change_id"]
    parcel.refresh_from_db()
    assert parcel.coins == 50


def test_placement_payload_and_clear(gm_connection, call, parcel, tower):
    secret = gm_connection[1]
    _, res = call(secret, "propose_parcel_placement", parcel_id=parcel.pk, location_id=tower.pk)
    assert res["structuredContent"]["payload"] == {
        "parcel_id": parcel.pk,
        "location_id": tower.pk,
    }
    other = LootParcel.objects.create(club=parcel.club, name="Other", coins=1, location=tower)
    _, res = call(secret, "propose_parcel_update", parcel_id=other.pk, clear_location=True)
    assert res["structuredContent"]["payload"]["location_id"] is None


def test_update_argument_errors(gm_connection, call, parcel, tower):
    secret = gm_connection[1]
    err, _ = call(secret, "propose_parcel_update", parcel_id=parcel.pk)
    assert err
    err, _ = call(
        secret,
        "propose_parcel_update",
        parcel_id=parcel.pk,
        location_id=tower.pk,
        clear_location=True,
    )
    assert err


def test_validation_error_is_a_tool_error(gm_connection, call):
    err, res = call(gm_connection[1], "propose_parcel", name="Empty")
    assert err
    assert "coins" in str(res).lower() or "item" in str(res).lower()
    err, _ = call(gm_connection[1], "propose_parcel", name="Bad", coins=5, kind="huge")
    assert err


def test_parcel_tools_are_registered():
    import asyncio

    names = {t.name for t in asyncio.run(server.list_tools())}
    assert set(TOOLS) <= names
