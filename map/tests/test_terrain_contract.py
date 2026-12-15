import pytest
from django.template.loader import render_to_string

from accounts.design_tokens import contrast_ratio
from map.models import Location, Tile
from map.services import prune_tile, set_terrain
from map.terrain import TERRAIN_BY_KEY, TERRAINS, Terrain, terrain_label

pytestmark = [pytest.mark.story("M20"), pytest.mark.django_db]


def test_set_terrain_creates_and_changes_tiles(hex_map):
    Tile.objects.create(map=hex_map, q=2, r=0, terrain="water")
    tiles = set_terrain(hex_map, [(1, 0), (2, 0), (1, 0)], "forest")
    assert [(t.q, t.r) for t in tiles] == [(1, 0), (2, 0)]
    assert set(Tile.objects.filter(map=hex_map).values_list("terrain", flat=True)) == {"forest", ""}
    assert Tile.objects.get(map=hex_map, q=2, r=0).terrain == "forest"


def test_unknown_terrain_is_refused(hex_map):
    with pytest.raises(ValueError):
        set_terrain(hex_map, [(1, 0)], "lava")
    assert not Tile.objects.filter(map=hex_map, q=1, r=0).exists()


def test_clearing_prunes_empty_tiles_only(hex_map, tile_location):
    set_terrain(hex_map, [(1, 0), (5, 5)], "hills")
    set_terrain(hex_map, [(0, 0)], "swamp")
    kept = set_terrain(hex_map, [(0, 0), (1, 0), (5, 5), (9, 9)], "")
    assert {(t.q, t.r) for t in kept} == {(0, 0), (1, 0)}
    assert not Tile.objects.filter(map=hex_map, q=5, r=5).exists()
    assert not Tile.objects.filter(map=hex_map, q=9, r=9).exists()
    assert Tile.objects.get(map=hex_map, q=0, r=0).is_safe_town


def test_prune_keeps_terrain_tile_after_last_location_deleted(hex_map, tile_location):
    tile = tile_location.tile
    set_terrain(hex_map, [(1, 0)], "desert")
    Location.objects.filter(pk=tile_location.pk).delete()
    tile.refresh_from_db()
    assert prune_tile(tile) is False
    assert Tile.objects.filter(pk=tile.pk).exists()


@pytest.mark.parametrize("style", TERRAINS, ids=lambda s: s.key)
def test_base_colours_keep_text_readable(style):
    assert contrast_ratio("#2b2622", style.base) >= 4.5
    assert contrast_ratio("#6b625a", style.base) >= 3


def test_defs_partial_renders_one_pattern_per_terrain():
    html = render_to_string("map/_terrain_defs.html", {"svg_id": "hexmap-7", "terrains": TERRAINS})
    assert html.count("<pattern") == 7
    for style in TERRAINS:
        assert f'id="hexmap-7-terrain-{style.key}"' in html
    assert "style=" not in html
    assert "<image" not in html
    two = render_to_string("map/_terrain_defs.html", {"svg_id": "x", "terrains": TERRAINS[:2]})
    assert two.count("<pattern") == 2


def test_catalogue_order_and_labels():
    assert Terrain.values == [
        "forest", "plains", "hills", "mountains", "water", "swamp", "desert",
    ]  # fmt: skip
    assert set(TERRAIN_BY_KEY) == set(Terrain.values)
    assert terrain_label("forest") == "Forest"
    assert terrain_label("") == ""
    assert terrain_label("lava") == ""
