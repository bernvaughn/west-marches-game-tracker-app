"""Tile visits from a table wrap-up and the guest GM review page."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from map.models import HexMap, Location, Tile, TileVisit
from play_sessions.models import TableUpdate
from play_sessions.tests.test_wrapup_location_offers import make
from play_sessions.tests.test_wrapup_view_tables import (
    _seat,
    post_data,
    url,
)
from play_sessions.tests.test_wrapup_view_tables import gm_b as gm_b
from play_sessions.tests.test_wrapup_view_tables import guest_setup as guest_setup
from play_sessions.tests.test_wrapup_view_tables import session as session
from play_sessions.tests.test_wrapup_view_tables import two as two

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2427")]


@pytest.fixture
def wilds(club):
    world = HexMap.objects.create(club=club, name="Wilds")
    tile = Tile.objects.create(map=world, q=3, r=-1)
    Location.objects.create(tile=tile, name="Mill")
    Location.objects.create(tile=tile, name="Ruins")
    return world


def test_gm_records_each_tile_for_their_players(
    login, club, session, two, game_master, wilds, player
):
    table, _, aria, _ = two
    second = _seat(club, session, table, player, "Bo")
    client = login(game_master)
    link = url(club, session, table)
    page = BeautifulSoup(client.get(link).content, "html.parser")
    fold = page.select_one('[name="visited_tiles"]').find_parent("details")
    assert not fold.has_attr("open")
    assert "Tiles visited (optional)" in fold.text
    assert "Mill, Ruins" in fold.text
    data = post_data(
        table, [aria, second], "gm", visited_tiles=[f"{wilds.pk}:3:-1"], other_tiles="3,-1; 2,-1"
    )
    assert client.post(link, data).status_code == 302
    assert sorted(
        TileVisit.objects.filter(map=wilds).values_list("character_id", "q", "r")
    ) == sorted((c.pk, q, -1) for c in (aria, second) for q in (2, 3))


def test_guest_tiles_wait_for_approval(login, club, session, guest_setup, game_master, wilds):
    guest, table, char = guest_setup
    data = post_data(table, [char], "send", other_tiles="-3,2")
    assert login(guest).post(url(club, session, table), data).status_code == 302
    update = TableUpdate.objects.get(table=table)
    assert update.payload["visited_tiles"] == [{"map_id": wilds.pk, "q": -3, "r": 2}]
    assert not TileVisit.objects.exists()
    review = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    gm = login(game_master)
    page = BeautifulSoup(gm.get(review).content, "html.parser")
    assert "Wilds, tile (-3, 2)" in page.text
    assert "q,r" not in page.text
    checked = page.select_one('input[name="visited_tiles"]:checked')
    assert checked["value"] == f"{wilds.pk}:-3:2"
    assert checked.find_parent("details").has_attr("open")
    data = post_data(table, [char], "apply", action="approve", visited_tiles=[checked["value"]])
    assert gm.post(review, data).status_code == 302
    assert TileVisit.objects.get(map=wilds, q=-3, r=2).character == char


@pytest.mark.parametrize("other", ["1,2,3", "2147483648,0", ";".join(f"{q},1" for q in range(51))])
def test_invalid_coordinates_reopen_fold(login, club, session, two, game_master, wilds, other):
    table, _, aria, _ = two
    response = login(game_master).post(
        url(club, session, table), post_data(table, [aria], "bad", other_tiles=other)
    )
    page = BeautifulSoup(response.content, "html.parser")
    assert page.select_one('[name="other_tiles"]').find_parent("details").has_attr("open")
    assert response.context["form"].errors
    assert not TileVisit.objects.exists()


def test_map_off_hides_visits(login, club, session, two, game_master, wilds, club_features_off):
    club_features_off(club, "map")
    body = login(game_master).get(url(club, session, two[0])).content
    assert b"Tiles visited" not in body
    assert b"other_tiles" not in body


def test_parcel_reload_keeps_tiles(login, club, session, two, game_master, wilds):
    mill = Location.objects.for_club(club).get(name="Mill")
    make(club, mill, one_time=True)
    gm = login(game_master)
    selection = [f"{wilds.pk}:3:-1"]
    page = gm.get(
        url(club, session, two[0]),
        {
            "location": mill.pk,
            "visited_tiles": selection,
            "other_tiles": "-1,2",
            "other_tiles_map": wilds.pk,
        },
    )
    link = page.context["location_offers"][0]["url"]
    form = gm.get(link).context["form"]
    assert form["visited_tiles"].value() == selection
    assert form["other_tiles"].value() == "-1,2"


def test_map_choices_stay_in_club(login, club, session, two, game_master, wilds, other_club):
    foreign = HexMap.objects.create(club=other_club, name="Foreign")
    old = HexMap.objects.create(club=club, name="Old", archived=True)
    hills = HexMap.objects.create(club=club, name="Hills")
    gm = login(game_master)
    table, _, aria, _ = two
    link = url(club, session, table)
    form = gm.get(link).context["form"]
    assert set(dict(form.fields["other_tiles_map"].choices)) == {str(wilds.pk), str(hills.pk)}
    data = post_data(
        table,
        [aria],
        "bad-map",
        visited_tiles=[f"{foreign.pk}:0:0"],
        other_tiles_map=old.pk,
        other_tiles="0,1",
    )
    errors = gm.post(link, data).context["form"].errors
    assert "visited_tiles" in errors and "other_tiles_map" in errors
    assert not TileVisit.objects.exists()


@pytest.mark.story("U2431")
def test_fold_labels_use_plain_names(login, club, session, two, game_master, wilds):
    table, _, _, _ = two
    Tile.objects.create(map=wilds, q=1, r=1, is_safe_town=True)
    Tile.objects.update_or_create(map=wilds, q=0, r=0, defaults={"is_safe_town": True})
    page = BeautifulSoup(login(game_master).get(url(club, session, table)).content, "html.parser")
    fold = page.select_one('[name="visited_tiles"]').find_parent("details")
    assert "Mill, Ruins" in fold.text
    assert "Town, tile (0, 0)" in fold.text and "Town, tile (1, 1)" in fold.text
    assert "q,r" not in page.text
    assert "like 2,-1. Separate tiles with a semicolon." in fold.text


@pytest.mark.story("U2431")
def test_unnamed_tile_label_matches_tile_page(login, club, session, two, game_master, wilds):
    table, _, aria, _ = two
    client = login(game_master)
    link = url(club, session, table)
    data = post_data(table, [aria], "gm", other_tiles="3,2")
    page = BeautifulSoup(client.post(link, data, follow=True).content, "html.parser")
    assert page.select_one("[data-summary-tiles]").text.strip() == (
        "Visits recorded: Wilds, tile (3, 2)."
    )


@pytest.mark.story("U2431")
def test_saved_summary_names_tiles(login, club, session, two, game_master, wilds):
    table, _, aria, _ = two
    client = login(game_master)
    link = url(club, session, table)
    data = post_data(table, [aria], "gm", visited_tiles=[f"{wilds.pk}:3:-1"])
    response = client.post(link, data, follow=True)
    page = BeautifulSoup(response.content, "html.parser")
    assert page.select_one("[data-summary-tiles]").text.strip() == "Visits recorded: Mill, Ruins."
    assert "No loot, XP or points were given." not in page.text


@pytest.mark.story("U2431")
def test_approved_guest_update_summary_names_tiles(
    login, club, session, guest_setup, game_master, wilds
):
    guest, table, char = guest_setup
    data = post_data(table, [char], "send", visited_tiles=[f"{wilds.pk}:3:-1"])
    login(guest).post(url(club, session, table), data)
    update = TableUpdate.objects.get(table=table)
    review = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    gm = login(game_master)
    page = BeautifulSoup(gm.get(review).content, "html.parser")
    assert "Mill, Ruins" in page.text and "q,r" not in page.text
    assert "visits on 1 tile" in response_give(page)
    data = post_data(table, [char], "apply", action="approve", visited_tiles=[f"{wilds.pk}:3:-1"])
    assert gm.post(review, data).status_code == 302
    summary = BeautifulSoup(gm.get(url(club, session, table)).content, "html.parser")
    assert "Visits recorded: Mill, Ruins." in summary.text
    assert "No loot, XP or points were given." not in summary.text


def response_give(page):
    box = page.select_one("[data-wrapup-give]")
    return box.text if box else ""
