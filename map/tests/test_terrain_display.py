import pytest
from django.urls import reverse

from map.models import Tile, TileVisit
from map.render import build_cells
from map.services import set_terrain

pytestmark = [pytest.mark.story("M21"), pytest.mark.django_db]


def url(name, club, map_id, *extra):
    return reverse(f"map:{name}", args=[club.slug, map_id, *extra])


@pytest.fixture
def terrain_map(hex_map, character):
    """A visited forest tile and an unvisited swamp tile."""
    Tile.objects.create(map=hex_map, q=1, r=0)
    Tile.objects.create(map=hex_map, q=-1, r=0)
    set_terrain(hex_map, [(1, 0)], "forest")
    set_terrain(hex_map, [(-1, 0)], "swamp")
    TileVisit.objects.create(map=hex_map, character=character, q=1, r=0)
    return hex_map


def test_full_view_shows_pattern_label_and_legend(login, club, game_master, terrain_map):
    body = login(game_master).get(url("detail", club, terrain_map.pk)).content.decode()
    assert f'fill="url(#hexmap-{terrain_map.pk}-terrain-forest)"' in body
    assert "hex-terrain" in body
    assert "(1, 0) Forest</title>" in body
    assert 'aria-label="Tile (1, 0) Forest"' in body
    assert "map-legend-group" in body
    assert f"hexmap-{terrain_map.pk}-legend-terrain-forest" in body


def test_no_terrain_renders_as_before(login, club, game_master, hex_map):
    client = login(game_master)
    for name in ("detail", "print"):
        body = client.get(url(name, club, hex_map.pk)).content.decode()
        assert "<defs>" not in body
        assert "-terrain-" not in body
        assert "map-legend-group" not in body
        assert "hex-terrain" not in body
        assert 'class="hex hex-empty"' in body


def _assert_only_visible(body):
    assert "Forest" in body and "terrain-forest" in body
    for leak in ("swamp", "Swamp"):
        assert leak not in body


def test_player_views_hide_unvisited_terrain(login, club, game_master, character, terrain_map):
    q = f"?view=players&characters={character.pk}"
    client = login(game_master)
    for name in ("detail", "print"):
        _assert_only_visible(client.get(url(name, club, terrain_map.pk) + q).content.decode())
    assert client.get(url("tile", club, terrain_map.pk, -1, 0) + q).status_code == 404


def test_session_pack_hides_unvisited_terrain(login, club, player, character, terrain_map):
    pack = reverse("characters:print_session_pack", args=[club.slug, character.pk])
    body = login(player).post(pack, {"pack": "1", "map": "1"}).content.decode()
    _assert_only_visible(body)


def test_terrain_with_location_shows_both(login, club, game_master, hex_map, tile_location):
    set_terrain(hex_map, [(1, 0)], "water")
    cells = {(c["q"], c["r"]): c for c in build_cells(hex_map, 0, 0, 2)["cells"]}
    cell = cells[(1, 0)]
    assert cell["terrain"] == "water" and cell["inner_points"]
    body = login(game_master).get(url("detail", club, hex_map.pk)).content.decode()
    assert f'fill="url(#hexmap-{hex_map.pk}-terrain-water)"' in body
    assert 'class="hex-inner"' in body and 'fill="red"' in body


def test_tile_popup_shows_terrain(login, club, game_master, terrain_map):
    client = login(game_master)
    for extra in ({}, {"HTTP_HX_REQUEST": "true"}):
        body = client.get(url("tile", club, terrain_map.pk, 1, 0), **extra).content.decode()
        assert "Terrain: Forest" in body
    Tile.objects.create(map=terrain_map, q=2, r=0)
    assert "Terrain:" not in client.get(url("tile", club, terrain_map.pk, 2, 0)).content.decode()
