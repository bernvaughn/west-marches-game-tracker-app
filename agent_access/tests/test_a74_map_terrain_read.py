"""A74: agents list maps and read map terrain."""

import pytest
from django.utils import timezone

from agent_access.mcp import tools_map
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.tokens import create_token
from map.models import HexMap, Tile, TileVisit
from map.services import record_visits, set_terrain
from map.visibility import visible_positions_for

pytestmark = [pytest.mark.django_db, pytest.mark.story("A74")]


def _structured(res):
    return res["structuredContent"]


@pytest.fixture
def hex_map(club):
    return HexMap.objects.create(club=club, name="World")


@pytest.fixture
def player_ctx(club, player):
    conn = create_token(player, club, "Player agent")
    return AgentContext(connection=conn, user=player, club=club)


def test_gm_lists_maps_including_archived_by_name(call, gm_connection, club, other_club):
    _, secret = gm_connection
    HexMap.objects.create(club=club, name="Zed")
    HexMap.objects.create(club=club, name="Old", archived=True)
    HexMap.objects.create(club=club, name="Alpha")
    HexMap.objects.create(club=other_club, name="Foreign")
    err, res = call(secret, "list_maps")
    assert not err
    maps = _structured(res)["maps"]
    assert [(m["name"], m["archived"]) for m in maps] == [
        ("Alpha", False),
        ("Old", True),
        ("Zed", False),
    ]


def test_player_does_not_see_archived_map(player_ctx, club):
    HexMap.objects.create(club=club, name="Live")
    old = HexMap.objects.create(club=club, name="Old", archived=True)
    assert [m["name"] for m in tools_map.list_maps(player_ctx)["maps"]] == ["Live"]
    with pytest.raises(ToolError, match="No map"):
        tools_map.get_map_terrain(player_ctx, map_id=old.pk)


def test_gm_reads_window(call, gm_connection, hex_map):
    _, secret = gm_connection
    set_terrain(hex_map, [(1, 0), (0, 1), (20, 0)], "forest")
    Tile.objects.create(map=hex_map, q=2, r=0)
    err, res = call(secret, "get_map_terrain", map_id=hex_map.pk, q=0, r=0, radius=3)
    assert not err
    data = _structured(res)
    assert data["map_id"] == hex_map.pk
    assert data["map_name"] == "World"
    assert data["radius"] == 3
    assert [(t["q"], t["r"]) for t in data["tiles"]] == [(1, 0), (0, 1)]
    assert data["tiles"][0] == {"q": 1, "r": 0, "terrain": "forest", "label": "Forest"}
    assert len(data["terrains"]) == 7
    assert data["terrains"][0] == {"key": "forest", "label": "Forest"}


def test_other_club_map_refused(call, gm_connection, other_club):
    _, secret = gm_connection
    foreign = HexMap.objects.create(club=other_club, name="Foreign")
    err, res = call(secret, "get_map_terrain", map_id=foreign.pk)
    assert err
    assert f"No map with id {foreign.pk} in this club." in res["content"][0]["text"]


def test_visible_positions_for(club, game_master, player, character, hex_map):
    assert visible_positions_for(game_master, club, hex_map) is None
    record_visits(hex_map, 1, 0, [character])
    assert visible_positions_for(player, club, hex_map) == {(0, 0), (1, 0)}
    character.archived_at = timezone.now()
    character.save()
    assert visible_positions_for(player, club, hex_map) == {(0, 0)}


def test_player_sees_only_visible_terrain(player_ctx, character, hex_map):
    set_terrain(hex_map, [(1, 0), (0, 1)], "water")
    TileVisit.objects.create(map=hex_map, q=1, r=0, character=character, date="2026-01-01")
    data = tools_map.get_map_terrain(player_ctx, map_id=hex_map.pk)
    assert [(t["q"], t["r"]) for t in data["tiles"]] == [(1, 0)]


@pytest.mark.parametrize("asked, expected", [(0, 1), (-5, 1), (99, 15), (4, 4)])
def test_radius_clamped(call, gm_connection, hex_map, asked, expected):
    _, secret = gm_connection
    err, res = call(secret, "get_map_terrain", map_id=hex_map.pk, radius=asked)
    assert not err
    assert _structured(res)["radius"] == expected
