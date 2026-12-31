import pytest
from django.urls import reverse

from map.models import Tile

pytestmark = [pytest.mark.django_db, pytest.mark.story("M22")]

WINDOW = {"q": 0, "r": 0, "radius": 1}


def url(club, hex_map):
    return reverse("map:terrain_paint", args=[club.slug, hex_map.pk])


def post(client, club, hex_map, terrain, tiles, window=WINDOW):
    return client.post(url(club, hex_map), {**window, "terrain": terrain, "tile": tiles})


def terrain_of(hex_map, q, r):
    tile = Tile.objects.filter(map=hex_map, q=q, r=r).first()
    return tile.terrain if tile else None


def test_get_shows_page(login, club, hex_map, club_admin):
    client = login(club_admin)
    resp = client.get(url(club, hex_map), WINDOW)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Paint terrain" in content
    assert content.count('name="tile"') == 7
    assert url(club, hex_map) in content


def test_sets_terrain_on_new_and_existing(login, club, hex_map, club_admin, tile_location):
    client = login(club_admin)
    resp = post(client, club, hex_map, "forest", ["1,0", "0,1", "-1,0"])
    assert resp.status_code == 302
    assert "radius=1" in resp["Location"]
    for q, r in [(1, 0), (0, 1), (-1, 0)]:
        assert terrain_of(hex_map, q, r) == "forest"
    follow = client.get(resp["Location"])
    assert "Set Forest on 3 tiles." in follow.content.decode()


def test_clear_prunes_and_keeps_location_tile(login, club, hex_map, club_admin, tile_location):
    client = login(club_admin)
    post(client, club, hex_map, "forest", ["1,0", "0,1"])
    post(client, club, hex_map, "", ["1,0", "0,1"])
    assert terrain_of(hex_map, 0, 1) is None
    assert terrain_of(hex_map, 1, 0) == ""


def test_outside_window_and_junk_ignored(login, club, hex_map, club_admin):
    client = login(club_admin)
    post(client, club, hex_map, "water", ["5,5", "a,b", "1", "0,1"])
    assert terrain_of(hex_map, 0, 1) == "water"
    assert terrain_of(hex_map, 5, 5) is None


def test_only_outside_window_is_error(login, club, hex_map, club_admin):
    client = login(club_admin)
    resp = post(client, club, hex_map, "water", ["5,5"])
    assert resp.status_code == 200
    assert "Pick at least one tile." in resp.content.decode()
    assert not Tile.objects.filter(map=hex_map).exclude(q=0, r=0).exists()


def test_unknown_terrain_refused(login, club, hex_map, club_admin):
    client = login(club_admin)
    resp = post(client, club, hex_map, "lava", ["0,1"])
    assert resp.status_code == 200
    assert "Pick a terrain from the list." in resp.content.decode()
    assert not Tile.objects.filter(map=hex_map).exclude(q=0, r=0).exists()


def test_empty_selection_refused(login, club, hex_map, club_admin):
    client = login(club_admin)
    resp = post(client, club, hex_map, "forest", [])
    assert resp.status_code == 200
    assert not Tile.objects.filter(map=hex_map).exclude(q=0, r=0).exists()


def test_player_refused(login, club, hex_map, player):
    client = login(player)
    assert client.get(url(club, hex_map)).status_code == 403
    assert post(client, club, hex_map, "forest", ["0,1"]).status_code == 403
    assert not Tile.objects.filter(map=hex_map).exclude(q=0, r=0).exists()


def test_other_club_map_404(login, club, other_map, club_admin):
    client = login(club_admin)
    assert client.get(url(club, other_map)).status_code == 404
    assert post(client, club, other_map, "forest", ["0,1"]).status_code == 404


def test_club_admin_and_archived_map(login, club, hex_map, club_admin):
    hex_map.archived = True
    hex_map.save()
    client = login(club_admin)
    assert post(client, club, hex_map, "hills", ["0,1"]).status_code == 302
    assert terrain_of(hex_map, 0, 1) == "hills"


def test_detail_link_for_editor_only(login, club, hex_map, club_admin, game_master, player):
    link = f"{url(club, hex_map)}?q=0&amp;r=0&amp;radius=2"
    detail = reverse("map:detail", args=[club.slug, hex_map.pk])
    admin = login(club_admin).get(detail, {"q": 0, "r": 0, "radius": 2})
    assert link in admin.content.decode()
    gm = login(game_master).get(detail, {"q": 0, "r": 0, "radius": 2})
    assert "Paint terrain" not in gm.content.decode()
    pl = login(player).get(detail)
    assert "Paint terrain" not in pl.content.decode()
