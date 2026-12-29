"""Treasure parcels placed at a map location (U2371)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.starter_review import starter_rows
from ledger.models import LootParcel
from map.models import Tile
from play_sessions.models import PlaySession, SessionTable, SessionWrapup

pytestmark = pytest.mark.django_db


def _edit_url(club, location):
    return reverse("map:location_edit", args=[club.slug, location.pk])


def _tile_url(club, location):
    tile = location.tile
    return reverse("map:tile", args=[club.slug, tile.map_id, tile.q, tile.r])


def _given_out(club, parcel_name, location, game_master):
    session = PlaySession.objects.create(
        club=club, title="Night of Bones", starts_at=timezone.now()
    )
    table = SessionTable.objects.create(session=session, name="Red table", gm=game_master)
    wrapup = SessionWrapup.objects.create(session=session, table=table, created_by=game_master)
    return LootParcel.objects.create(
        club=club, name=parcel_name, location=location, given_out_wrapup=wrapup
    )


@pytest.mark.story("U2371")
def test_ticking_places_and_unticking_clears(club, game_master, login, tile_location):
    here = LootParcel.objects.create(club=club, name="Goblin hoard", location=tile_location)
    free = LootParcel.objects.create(club=club, name="Silver spoons")
    client = login(game_master)
    page = client.get(_edit_url(club, tile_location)).content.decode()
    assert "Treasure here" in page and "Players never see this." in page
    assert f'value="{here.pk}" id="id_treasure_0" checked' in page
    data = {"name": "Old Watchtower", "treasure": [free.pk]}
    assert client.post(_edit_url(club, tile_location), data).status_code == 302
    here.refresh_from_db()
    free.refresh_from_db()
    assert here.location is None
    assert free.location == tile_location


@pytest.mark.story("U2371")
def test_other_place_label_and_given_out_untouched(club, game_master, login, tile_location):
    other_tile = Tile.objects.create(map=tile_location.tile.map, q=2, r=2)
    other = tile_location.__class__.objects.create(tile=other_tile, name="Old Mill")
    moved = LootParcel.objects.create(club=club, name="Moved loot", location=other)
    found = _given_out(club, "Dragon cache", tile_location, game_master)
    client = login(game_master)
    page = client.get(_edit_url(club, tile_location)).content.decode()
    assert "Moved loot (now at Old Mill)" in page
    assert "Dragon cache: found at Night of Bones, Red table" in page
    assert f'value="{found.pk}"' not in page
    client.post(
        _edit_url(club, tile_location),
        {"name": "Old Watchtower", "treasure": [moved.pk]},
    )
    moved.refresh_from_db()
    found.refresh_from_db()
    assert moved.location == tile_location
    assert found.location == tile_location
    assert found.given_out_wrapup_id
    forged = client.post(
        _edit_url(club, tile_location), {"name": "Old Watchtower", "treasure": [found.pk]}
    )
    assert forged.status_code == 200


@pytest.mark.story("U2371")
def test_foreign_parcel_is_not_placed(club, other_club, game_master, login, tile_location):
    foreign = LootParcel.objects.create(club=other_club, name="Theirs")
    login(game_master).post(
        _edit_url(club, tile_location), {"name": "Old Watchtower", "treasure": [foreign.pk]}
    )
    foreign.refresh_from_db()
    assert foreign.location is None


@pytest.mark.story("U2371")
def test_create_page_has_no_treasure_field(club, game_master, login, hex_map):
    url = reverse("map:location_create", args=[club.slug, hex_map.pk, 3, 3])
    assert "Treasure here" not in login(game_master).get(url).content.decode()


@pytest.mark.story("U237101")
def test_gm_sees_badge_player_and_view_as_players_do_not(
    club, game_master, player, login, tile_location
):
    tile_location.revealed_to_club = True
    tile_location.save()
    LootParcel.objects.create(club=club, name="Goblin hoard", location=tile_location)
    url = _tile_url(club, tile_location)
    gm = login(game_master)
    assert "Holds treasure" in gm.get(url).content.decode()
    assert "Holds treasure" not in gm.get(url, {"view": "players"}).content.decode()
    body = login(player).get(url).content.decode()
    assert "Old Watchtower" in body
    assert "Holds treasure" not in body


@pytest.mark.story("U237101")
def test_given_out_parcel_gives_no_badge(club, game_master, login, tile_location):
    _given_out(club, "Dragon cache", tile_location, game_master)
    body = login(game_master).get(_tile_url(club, tile_location)).content.decode()
    assert "Holds treasure" not in body


@pytest.mark.story("U237102")
def test_player_finds_no_trace_on_map_pages(club, player, login, tile_location, hex_map):
    tile_location.revealed_to_club = True
    tile_location.save()
    LootParcel.objects.create(club=club, name="Goblin hoard", location=tile_location)
    client = login(player)
    tile_url = _tile_url(club, tile_location)
    urls = [
        (reverse("map:index", args=[club.slug]), {}),
        (reverse("map:detail", args=[club.slug, hex_map.pk]), {}),
        (tile_url, {}),
        (tile_url, {"HTTP_HX_REQUEST": "true"}),
        (reverse("map:print", args=[club.slug, hex_map.pk]), {}),
    ]
    for url, extra in urls:
        response = client.get(url, **extra)
        assert response.status_code == 200
        body = response.content.decode()
        assert "Goblin hoard" not in body and "Holds treasure" not in body


@pytest.mark.story("U237103")
def test_starter_review_warns_about_parcel(club, tile_location):
    tile_location.is_starter = True
    tile_location.save()
    tile_location.tile.map.is_starter = True
    tile_location.tile.map.save()
    notes = {row["kind"]: row["note"] for row in starter_rows(club)}
    assert "loot parcel" not in notes["location"]
    LootParcel.objects.create(club=club, name="Goblin hoard", location=tile_location)
    notes = {row["kind"]: row["note"] for row in starter_rows(club)}
    assert "A loot parcel is placed here. Deleting the location keeps" in notes["location"]
    assert "also deletes its 1 location" in notes["map"]
    assert "A loot parcel is placed here" in notes["map"]
