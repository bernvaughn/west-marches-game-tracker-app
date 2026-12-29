"""A player token never sees a placed parcel (U2371)."""

import json

import pytest

from agent_access.mcp import tools_map
from agent_access.mcp.server import AgentContext
from agent_access.tokens import create_token
from ledger.models import LootParcel
from map.models import HexMap, Location, Tile

pytestmark = [pytest.mark.django_db, pytest.mark.story("U237102")]


def test_player_tools_never_name_the_parcel(club, player):
    hex_map = HexMap.objects.create(club=club, name="World")
    tile = Tile.objects.create(map=hex_map, q=1, r=0)
    place = Location.objects.create(tile=tile, name="Old Mill", revealed_to_club=True)
    LootParcel.objects.create(club=club, name="Goblin hoard", location=place)
    conn = create_token(player, club, "Player agent")
    ctx = AgentContext(connection=conn, user=player, club=club)
    maps = tools_map.list_maps(ctx)
    terrain = tools_map.get_map_terrain(ctx, map_id=hex_map.pk)
    text = json.dumps([maps, terrain], default=str)
    assert "Goblin hoard" not in text
    assert "Holds treasure" not in text
