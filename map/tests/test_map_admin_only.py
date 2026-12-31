"""Club admins make and shape maps. Game masters manage locations."""

import pytest
from django.urls import reverse

from agent_access.change_kinds import can_decide
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from map.models import Encounter, HexMap

pytestmark = [pytest.mark.story("U2414"), pytest.mark.django_db]

REFUSAL = "Only club admins can open this page."


def u(name, club, *args):
    return reverse(f"map:{name}", args=[club.slug, *args])


@pytest.fixture
def encounter(tile_location):
    return Encounter.objects.create(location=tile_location, description="Wolves")


def map_level_requests(club, hex_map):
    return [
        ("get", u("map_create", club), None),
        ("post", u("map_create", club), {"name": "New"}),
        ("get", u("map_edit", club, hex_map.pk), None),
        ("post", u("map_edit", club, hex_map.pk), {"name": "Renamed"}),
        ("get", u("terrain_paint", club, hex_map.pk), None),
        ("post", u("terrain_paint", club, hex_map.pk), {"terrain": "hills", "tiles": "0,1"}),
        ("post", u("xp", club), {}),
    ]


def test_admin_passes_map_level(login, club, club_admin, hex_map):
    c = login(club_admin)
    for method, path, data in map_level_requests(club, hex_map):
        if path == u("xp", club):
            continue
        resp = getattr(c, method)(path, data) if data is not None else c.get(path)
        assert resp.status_code in (200, 302), path


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_refused_map_level(request, login, club, hex_map, who):
    c = login(request.getfixturevalue(who))
    for method, path, data in map_level_requests(club, hex_map):
        resp = getattr(c, method)(path, data) if data is not None else c.get(path)
        assert resp.status_code == 403, path
        if who == "game_master":
            assert REFUSAL in resp.content.decode(), path
    hex_map.refresh_from_db()
    assert hex_map.name != "Renamed"


def test_xp_table_form_for_admin_only(login, club, club_admin, game_master, player):
    assert "<input" in login(club_admin).get(u("xp", club)).content.decode().split("<main")[-1]
    for who in (game_master, player):
        resp = login(who).get(u("xp", club))
        assert resp.status_code == 200
        assert "xp-" not in resp.content.decode().split("<main")[-1].replace("xp-table", "")


@pytest.mark.parametrize("who,ok", [("club_admin", True), ("game_master", True), ("player", False)])
def test_gm_rows_stay(request, login, club, hex_map, tile_location, encounter, who, ok):
    c = login(request.getfixturevalue(who))
    paths = [
        u("tile_terrain", club, hex_map.pk, 1, 0),
        u("location_create", club, hex_map.pk, 2, 0),
        u("location_edit", club, tile_location.pk),
        u("location_delete", club, tile_location.pk),
        u("encounter_create", club, tile_location.pk),
        u("encounter_edit", club, encounter.pk),
        u("encounter_delete", club, encounter.pk),
    ]
    for path in paths:
        status = c.get(path).status_code
        assert (status in (200, 302)) == ok, path
        if not ok:
            assert status == 403, path


def test_buttons_hidden_from_game_master(login, club, club_admin, game_master, hex_map):
    for who, shown in ((club_admin, True), (game_master, False)):
        c = login(who)
        index = c.get(u("index", club)).content.decode()
        detail = c.get(u("detail", club, hex_map.pk)).content.decode()
        assert ("New map" in index) is shown
        assert ("Paint terrain" in detail) is shown
        assert ("Rename or archive map" in detail) is shown
        assert (u("map_create", club) in index) is shown


def test_only_admin_decides_map_terrain_proposal(club, club_admin, game_master, gm_connection):
    hex_map = HexMap.objects.create(club=club, name="Wilds")
    kind = get_kind("map_terrain")
    payload = kind.validate(
        club,
        {"map_id": hex_map.pk, "tiles": [{"q": 3, "r": 0, "terrain": "forest"}]},
    )
    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="map_terrain",
        payload=payload,
        before=kind.snapshot(club, payload),
        status="pending",
    )
    assert can_decide(club_admin, club, change)
    assert not can_decide(game_master, club, change)
