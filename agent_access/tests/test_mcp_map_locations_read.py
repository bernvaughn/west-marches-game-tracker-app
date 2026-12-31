"""Agents read map locations and encounters."""

import datetime
import json

import pytest

from accounts.models import Membership
from agent_access.mcp import tools_map
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.tokens import create_token
from map.models import Encounter, FoundMark, HexMap, Location, Tile, TileVisit
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("STORY")]


def _structured(res):
    return res["structuredContent"]


@pytest.fixture
def hex_map(club):
    return HexMap.objects.create(club=club, name="World")


def _loc(hex_map, q, r, name, **kw):
    tile, _ = Tile.objects.get_or_create(map=hex_map, q=q, r=r)
    return Location.objects.create(tile=tile, name=name, **kw)


@pytest.fixture
def player_ctx(club, player):
    conn = create_token(player, club, "Player agent")
    return AgentContext(connection=conn, user=player, club=club)


@pytest.fixture
def aria(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Aria")


def test_gm_sees_everything(call, gm_connection, hex_map):
    _, secret = gm_connection
    b = _loc(hex_map, 1, 0, "Bravo", gm_notes="trap", is_starter=True, target_band="low")
    _loc(hex_map, 0, 0, "Alpha")
    Encounter.objects.create(location=b, date=None, description="undated")
    Encounter.objects.create(location=b, date=datetime.date(2026, 1, 2), description="dated")
    err, res = call(secret, "list_map_locations", map_id=hex_map.pk)
    assert not err
    data = _structured(res)
    assert [x["name"] for x in data["locations"]] == ["Alpha", "Bravo"]
    row = data["locations"][1]
    assert row["gm_notes"] == "trap" and row["is_starter"] is True
    assert row["band"]["key"] == "low"
    assert [e["text"] for e in row["encounters"]] == ["dated", "undated"]
    assert row["encounters"][0]["date"] == "2026-01-02"


def test_tile_filter_and_q_r_pair(call, gm_connection, hex_map):
    _, secret = gm_connection
    _loc(hex_map, 0, 0, "Alpha")
    _loc(hex_map, 1, 0, "Bravo")
    err, res = call(secret, "list_map_locations", map_id=hex_map.pk, q=1, r=0)
    assert [x["name"] for x in _structured(res)["locations"]] == ["Bravo"]
    err, res = call(secret, "list_map_locations", map_id=hex_map.pk, q=1)
    assert err


def test_club_admin_sees_gm_notes(club, club_admin, hex_map):
    _loc(hex_map, 0, 0, "Alpha", gm_notes="secret")
    conn = create_token(club_admin, club, "Admin agent")
    ctx = AgentContext(connection=conn, user=club_admin, club=club)
    rows = tools_map.list_map_locations(ctx, map_id=hex_map.pk)["locations"]
    assert rows[0]["gm_notes"] == "secret"


def test_player_sees_only_found_or_revealed(player_ctx, aria, hex_map):
    found = _loc(hex_map, 0, 0, "Foundplace", gm_notes="gmsecret")
    _loc(hex_map, 0, 0, "Hiddenplace")
    _loc(hex_map, 5, 5, "Faraway", revealed_to_club=False)
    far = _loc(hex_map, 6, 6, "Unseentile")
    FoundMark.objects.create(location=found, character=aria)
    FoundMark.objects.create(location=far, character=aria)
    _loc(hex_map, 0, 0, "Shown", revealed_to_club=True)
    data = tools_map.list_map_locations(player_ctx, map_id=hex_map.pk)
    assert sorted(x["name"] for x in data["locations"]) == ["Foundplace", "Shown"]
    assert data["total"] == 2
    blob = json.dumps(data)
    for hidden in ("Hiddenplace", "Faraway", "Unseentile", "gmsecret"):
        assert hidden not in blob
    assert "gm_notes" not in data["locations"][0]
    assert "is_starter" not in data["locations"][0]


def test_player_sees_found_location_on_visited_tile(player_ctx, aria, hex_map):
    loc = _loc(hex_map, 3, 3, "Visited")
    FoundMark.objects.create(location=loc, character=aria)
    TileVisit.objects.create(map=hex_map, character=aria, q=3, r=3)
    rows = tools_map.list_map_locations(player_ctx, map_id=hex_map.pk)["locations"]
    assert [x["name"] for x in rows] == ["Visited"]


def test_player_cannot_read_archived_or_foreign_map(player_ctx, club, other_club):
    old = HexMap.objects.create(club=club, name="Old", archived=True)
    foreign = HexMap.objects.create(club=other_club, name="Foreign")
    for m in (old, foreign):
        with pytest.raises(ToolError, match="No map"):
            tools_map.list_map_locations(player_ctx, map_id=m.pk)


def test_describe_lists_tool(call, gm_connection):
    _, secret = gm_connection
    err, res = call(secret, "describe_mcp", topic="map")
    assert not err
    text = res["content"][0]["text"]
    assert "list_map_locations" in text
    assert "Club admins make maps on the site" in text
