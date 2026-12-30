import pytest
from django.urls import reverse

from map.models import Encounter, Location, Tile, TileVisit

REQUESTS = [
    "Request discovered credit",
    "Request explored credit",
    "Request a found mark",
    "Request a visit",
]


def tile_url(club, hex_map, q=1, r=0):
    return reverse("map:tile", args=[club.slug, hex_map.pk, q, r])


def page(client, url):
    return client.get(url, follow=True).content.decode()


@pytest.mark.story("U240401")
@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_editor_sees_no_request_buttons(request, login, club, hex_map, tile_location, who):
    html = page(login(request.getfixturevalue(who)), tile_url(club, hex_map))
    assert "Edit discovered" in html
    for label in REQUESTS:
        assert label not in html


@pytest.mark.story("U240401")
def test_players_view_and_player_keep_request_buttons(
    login, club, hex_map, tile_location, game_master, player, character
):
    tile_location.revealed_to_club = True
    tile_location.save()
    html = page(login(game_master), tile_url(club, hex_map) + "?view=players")
    assert "Request a visit" in html
    html = page(login(player), tile_url(club, hex_map))
    assert "Request a visit" in html
    assert "Request discovered credit" in html


@pytest.mark.story("U240402")
def test_location_and_encounter_messages(login, club, hex_map, game_master):
    c = login(game_master)
    url = reverse("map:location_create", args=[club.slug, hex_map.pk, 2, 0])
    html = page(c, url) and c.post(url, {"name": "Sunken Shrine"}, follow=True).content.decode()
    assert "Added Sunken Shrine." in html
    loc = Location.objects.get(name="Sunken Shrine")
    edit = reverse("map:location_edit", args=[club.slug, loc.pk])
    html = c.post(edit, {"name": "Sunken Shrine"}, follow=True).content.decode()
    assert "Saved Sunken Shrine." in html
    enc = reverse("map:encounter_create", args=[club.slug, loc.pk])
    resp = c.post(enc, {"description": "Ghoul"}, follow=True)
    assert f"Added an encounter at {loc.name}." in resp.content.decode()
    assert Encounter.objects.filter(location=loc).exists()
    delete = reverse("map:location_delete", args=[club.slug, loc.pk])
    html = c.post(delete, follow=True).content.decode()
    assert "Deleted Sunken Shrine." in html


@pytest.mark.story("U240403")
def test_terrain_returns_to_tile_with_message(login, club, hex_map, game_master, tile_location):
    c = login(game_master)
    url = reverse("map:tile_terrain", args=[club.slug, hex_map.pk, 1, 0])
    resp = c.post(url, {"terrain": "swamp", "return_to": "tile"})
    assert resp["Location"] == tile_url(club, hex_map)
    assert "Terrain set to Swamp." in page(c, tile_url(club, hex_map))
    resp = c.post(url, {"terrain": "swamp"})
    assert resp["Location"].startswith(reverse("map:detail", args=[club.slug, hex_map.pk]))
    resp = c.post(url, {"terrain": "", "return_to": "tile"}, follow=True)
    assert "Terrain cleared." in resp.content.decode()
    assert Tile.objects.get(map=hex_map, q=1, r=0).terrain == ""


@pytest.mark.story("U240403")
def test_return_to_field_only_on_tile_page(login, club, hex_map, game_master, tile_location):
    c = login(game_master)
    assert 'name="return_to"' in page(c, tile_url(club, hex_map))
    popup = c.get(tile_url(club, hex_map), HTTP_HX_REQUEST="true").content.decode()
    assert 'name="return_to"' not in popup


@pytest.mark.story("U240404")
def test_visits_list_and_plural(login, club, hex_map, game_master, character, second_character):
    c = login(game_master)
    url = reverse("map:visits", args=[club.slug, hex_map.pk, 1, 0])
    data = {"action": "add", "characters": [character.pk], "date": "2026-01-05"}
    html = c.post(url, data, follow=True).content.decode()
    assert "Recorded 1 new visit." in html
    assert f'id="vis-{character.pk}"' not in html
    assert f'id="vis-{second_character.pk}"' in html
    data["characters"] = [second_character.pk]
    assert "Recorded 1 new visit." in c.post(url, data, follow=True).content.decode()
    assert TileVisit.objects.filter(map=hex_map).count() == 2


@pytest.mark.story("U240404")
def test_visits_plural_for_two(login, club, hex_map, game_master, character, second_character):
    c = login(game_master)
    url = reverse("map:visits", args=[club.slug, hex_map.pk, 1, 0])
    data = {"action": "add", "characters": [character.pk, second_character.pk]}
    data["date"] = "2026-01-05"
    assert "Recorded 2 new visits." in c.post(url, data, follow=True).content.decode()
