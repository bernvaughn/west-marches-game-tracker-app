"""Tests for the starter map (U1057)."""

import pytest
from django.urls import reverse

from accounts.models import Club, User
from accounts.starter_content import seed_starter_content
from config import plans
from map.models import Encounter, FoundMark, HexMap, Location
from map.starter import seed_starter_map

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1057")]

BADGE = ">Starter<"


def _owned(plan):
    owner = User.objects.create_user(f"{plan}@example.com", password="pw", display_name="O")
    owner.plan = plan
    owner.save()
    return Club.objects.create(name="C", slug=f"c-{plan}", owner=owner)


def url(name, club, *args):
    return reverse(f"map:{name}", args=[club.slug, *args])


@pytest.fixture
def starter(club):
    return seed_starter_map(club)


def test_plus_club_gets_map_and_locations():
    club = _owned(plans.PLUS)
    seed_starter_content(club)
    hex_map = HexMap.objects.get(club=club)
    assert hex_map.name == "The Town" and hex_map.is_starter
    assert hex_map.tiles.get(q=0, r=0).is_safe_town
    got = {
        (loc.tile.q, loc.tile.r): (loc.name, loc.player_notes)
        for loc in Location.objects.filter(tile__map=hex_map)
    }
    assert got == {
        (0, -1): (
            "The Old Watchtower",
            "A stone tower on the ridge. Nobody has kept watch there for years.",
        ),
        (1, 0): ("The Mill", "A water mill on the river. The farmers bring their grain here."),
        (-1, 1): (
            "Barrow Hill",
            "A grassy hill with old burial mounds. People keep away after dark.",
        ),
    }
    for loc in Location.objects.filter(tile__map=hex_map):
        assert loc.is_starter and not loc.revealed_to_club
        assert not Encounter.objects.filter(location=loc).exists()
        assert not loc.credits.exists()
    assert not FoundMark.objects.exists()


def test_free_club_gets_no_map():
    club = _owned(plans.FREE)
    seed_starter_content(club)
    assert not HexMap.objects.filter(club=club).exists()


def test_delete_one_location_keeps_the_rest(login, club, game_master, starter):
    c = login(game_master)
    mill = Location.objects.get(name="The Mill")
    c.post(url("location_delete", club, mill.pk))
    assert c.get(url("detail", club, starter.pk)).status_code == 200
    others = Location.objects.filter(tile__map=starter)
    assert others.count() == 2
    for loc in others:
        assert c.get(url("tile", club, starter.pk, loc.tile.q, loc.tile.r)).status_code == 200


def test_gm_sees_badge(login, club, game_master, starter):
    c = login(game_master)
    assert BADGE in c.get(url("index", club)).content.decode()
    tile = Location.objects.get(name="The Mill").tile
    assert BADGE in c.get(url("tile", club, starter.pk, tile.q, tile.r)).content.decode()


def test_player_sees_no_badge(login, club, player, starter):
    Location.objects.update(revealed_to_club=True)
    c = login(player)
    tile = Location.objects.get(name="The Mill").tile
    assert BADGE not in c.get(url("index", club)).content.decode()
    assert BADGE not in c.get(url("detail", club, starter.pk)).content.decode()
    page = c.get(url("tile", club, starter.pk, tile.q, tile.r))
    assert BADGE not in page.content.decode()


def test_edit_views_clear_the_mark(login, club, game_master, starter):
    c = login(game_master)
    loc = Location.objects.get(name="The Mill")
    c.post(url("map_edit", club, starter.pk), {"name": "Hollow"})
    c.post(url("location_edit", club, loc.pk), {"name": "Old Mill"})
    starter.refresh_from_db()
    loc.refresh_from_db()
    assert not starter.is_starter and not loc.is_starter
    assert Location.objects.filter(is_starter=True).count() == 2
