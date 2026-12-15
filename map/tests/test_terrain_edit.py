import pytest
from django.urls import reverse

from map import demo
from map.admin import TileAdmin
from map.models import HexMap, Tile
from player_characters.models import Character

HX = {"HTTP_HX_REQUEST": "true"}


def turl(club, hex_map, q, r):
    return reverse("map:tile_terrain", args=[club.slug, hex_map.pk, q, r])


def tile_page(club, hex_map, q, r):
    return reverse("map:tile", args=[club.slug, hex_map.pk, q, r])


def terrain_at(hex_map, q, r):
    tile = Tile.objects.filter(map=hex_map, q=q, r=r).first()
    return tile.terrain if tile else None


@pytest.mark.story("M20")
@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_editor_sets_changes_clears(request, login, club, hex_map, who):
    client = login(request.getfixturevalue(who))
    Tile.objects.create(map=hex_map, q=2, r=-1, is_safe_town=False)
    for value, expected in [("forest", "forest"), ("water", "water"), ("", "")]:
        resp = client.post(turl(club, hex_map, 2, -1), {"terrain": value})
        assert resp.status_code == 302
        assert resp["Location"].endswith(
            reverse("map:detail", args=[club.slug, hex_map.pk]) + "?q=2&r=-1"
        )
        assert terrain_at(hex_map, 2, -1) in (expected, None)


@pytest.mark.story("M20")
def test_empty_position_creates_and_prunes(login, club, hex_map, game_master, tile_location):
    client = login(game_master)
    client.post(turl(club, hex_map, 3, 3), {"terrain": "hills"})
    assert terrain_at(hex_map, 3, 3) == "hills"
    client.post(turl(club, hex_map, 3, 3), {"terrain": ""})
    assert terrain_at(hex_map, 3, 3) is None
    client.post(turl(club, hex_map, 0, 0), {"terrain": "plains"})
    client.post(turl(club, hex_map, 0, 0), {})
    client.post(turl(club, hex_map, 1, 0), {"terrain": "plains"})
    client.post(turl(club, hex_map, 1, 0), {"terrain": ""})
    assert terrain_at(hex_map, 0, 0) == ""
    assert terrain_at(hex_map, 1, 0) == ""


@pytest.mark.story("M20")
def test_player_refused_and_other_club_404(
    login, club, hex_map, other_map, player, game_master, other_club
):
    client = login(player)
    assert client.get(turl(club, hex_map, 2, 2)).status_code == 403
    assert client.post(turl(club, hex_map, 2, 2), {"terrain": "forest"}).status_code == 403
    assert terrain_at(hex_map, 2, 2) is None
    resp = login(game_master).post(turl(club, other_map, 2, 2), {"terrain": "forest"})
    assert resp.status_code == 404
    assert terrain_at(other_map, 2, 2) is None


@pytest.mark.story("M20")
def test_unknown_key_rejected(login, club, hex_map, game_master):
    client = login(game_master)
    client.post(turl(club, hex_map, 2, 2), {"terrain": "forest"})
    resp = client.post(turl(club, hex_map, 2, 2), {"terrain": "lava"})
    assert resp.status_code == 200
    assert resp.context["form"].errors
    assert terrain_at(hex_map, 2, 2) == "forest"


@pytest.mark.story("M20")
def test_popup_form_for_editors_only(login, club, hex_map, game_master, player, tile_location):
    page = tile_page(club, hex_map, 1, 0)
    gm = login(game_master)
    for kwargs in (HX, {}):
        body = gm.get(page, **kwargs).content.decode()
        assert "Save terrain" in body and turl(club, hex_map, 1, 0) in body
    services_body = login(player).get(page, **HX).content.decode()
    assert "Save terrain" not in services_body
    assert turl(club, hex_map, 1, 0) not in services_body


@pytest.mark.story("M20")
def test_archived_map_still_editable(login, club, hex_map, game_master):
    hex_map.archived = True
    hex_map.save()
    login(game_master).post(turl(club, hex_map, 2, 2), {"terrain": "swamp"})
    assert terrain_at(hex_map, 2, 2) == "swamp"


@pytest.mark.story("M20")
def test_get_shows_current_value_and_back_link(login, club, hex_map, game_master):
    client = login(game_master)
    client.post(turl(club, hex_map, 2, 2), {"terrain": "desert"})
    body = client.get(turl(club, hex_map, 2, 2)).content.decode()
    assert 'value="desert" selected' in body
    assert tile_page(club, hex_map, 2, 2) in body


@pytest.mark.story("M20")
def test_admin_lists_terrain():
    assert "terrain" in TileAdmin.list_display and "terrain" in TileAdmin.list_filter


@pytest.mark.story("M20")
def test_demo_terrain_is_idempotent(club, hex_map, character):
    Character.objects.filter(pk=character.pk).update(name="Aria Windrunner")
    Character.objects.create(club=club, owner=character.owner, name="Borin Stonefist")
    HexMap.objects.filter(pk=hex_map.pk).update(name="The Marches")
    demo.seed(club)
    first = set(
        Tile.objects.filter(map=hex_map).exclude(terrain="").values_list("q", "r", "terrain")
    )
    assert len(first) >= 6
    demo.seed(club)
    second = set(
        Tile.objects.filter(map=hex_map).exclude(terrain="").values_list("q", "r", "terrain")
    )
    assert first == second
