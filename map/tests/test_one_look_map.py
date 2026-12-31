import pytest
from django.urls import reverse

from map.models import MapRequest, TileVisit
from map.services import add_to_credit


def _u(name, club, *args):
    return reverse(f"map:{name}", args=[club.slug, *args])


def _tile(club, hex_map, q=1, r=0):
    return _u("tile", club, hex_map.pk, q, r)


@pytest.mark.story("U639")
def test_edit_pages_have_back_links(login, club, hex_map, tile_location, game_master, club_admin):
    c = login(game_master)
    admin = login(club_admin)
    tile = _tile(club, hex_map)
    cases = [
        (_u("map_create", club), "Back to maps", _u("index", club)),
        (_u("map_edit", club, hex_map.pk), "Back to the map", _u("detail", club, hex_map.pk)),
        (_u("location_create", club, hex_map.pk, 2, 0), "Back to the tile", None),
        (_u("location_edit", club, tile_location.pk), "Back to the tile", tile),
        (_u("location_delete", club, tile_location.pk), "Back to the tile", tile),
        (_u("encounter_create", club, tile_location.pk), "Back to the tile", tile),
    ]
    map_level = {cases[0][0], cases[1][0]}
    for url, label, target in cases:
        client = admin if url in map_level else c
        body = client.get(url).content.decode()
        assert label in body, url
        if target:
            assert f'href="{target}"' in body, url


@pytest.mark.story("U644")
def test_print_page_has_shared_print_button(login, club, hex_map, game_master):
    body = login(game_master).get(_u("print", club, hex_map.pk)).content.decode()
    assert body.count("data-wm-print") == 1
    assert "print command" not in body


@pytest.mark.story("U660")
def test_credit_and_found_empty_are_compact(login, club, tile_location, game_master):
    c = login(game_master)
    for url in (
        _u("found", club, tile_location.pk),
        _u("credit", club, tile_location.pk, "discovered"),
    ):
        assert "wm-empty--compact" in c.get(url).content.decode(), url


@pytest.mark.story("U642")
def test_bulk_approve_dash_and_empty_row(
    login, club, game_master, player, character, tile_location, hex_map, other_character
):
    add_to_credit(tile_location, "discovered", [other_character])
    TileVisit.objects.create(map=hex_map, q=1, r=0, character=character)
    login(player).post(
        _u("request_credit", club, "discovered", tile_location.pk),
        {"characters": [character.pk], "date": "2026-01-02", "note": ""},
    )
    req = MapRequest.objects.get()
    body = (
        login(game_master)
        .get(_u("request_bulk_approve", club) + f"?requests={req.pk}")
        .content.decode()
    )
    assert "No approvable requests were selected" not in body
    assert "wm-data-empty" in body
    assert "No requests of this kind in your selection." in body
