import pytest
from django.urls import reverse

from accounts.models import Membership
from map.services import record_visits
from player_characters.models import Character


def url(name, club, *args):
    return reverse(f"map:{name}", args=[club.slug, *args])


def page(client, name, club, *args, query=""):
    return client.get(url(name, club, *args) + query).content.decode()


@pytest.mark.story("UPRNUM")
def test_two_characters_fold_the_picker(
    login, club, hex_map, tile_location, player, player_character, second_character
):
    record_visits(hex_map, 1, 0, [player_character])
    body = page(login(player), "detail", club, hex_map.pk)
    assert '<details class="map-picker-fold">' in body
    start = body.index("<details")
    end = body.index("</details>", start)
    fold = body[start:end]
    assert "Showing: Aria" in fold and "Change" in fold
    assert "map-picker-form" in fold and f'id="pick-{second_character.pk}"' in fold
    assert "Changing it here changes only the map" in fold
    assert "Aria" in body and "Borin" in fold


@pytest.mark.story("UPRNUM")
def test_picking_another_character_changes_the_map(
    login, club, hex_map, tile_location, player, player_character, second_character
):
    record_visits(hex_map, 1, 0, [player_character])
    tile = url("tile", club, hex_map.pk, 1, 0)
    assert tile in page(login(player), "detail", club, hex_map.pk)
    body = page(
        login(player), "detail", club, hex_map.pk, query=f"?characters={second_character.pk}"
    )
    assert "Showing: Borin" in body
    assert tile not in body


@pytest.mark.story("UPRNUM")
def test_one_character_sees_only_the_line(login, club, hex_map, player, player_character):
    body = page(login(player), "detail", club, hex_map.pk)
    assert "Showing: Aria" in body
    assert "map-picker-form" not in body
    assert "<details" not in body.split("map-picker")[1]


@pytest.mark.story("UPRNUM")
def test_many_picked_characters_are_shortened(
    login, club, hex_map, game_master, player, player_character, second_character
):
    owner = Membership.objects.get(user=player, club=club)
    extra = [Character.objects.create(club=club, owner=owner, name=n) for n in ("Cy", "Dax")]
    ids = [player_character, second_character, *extra]
    q = "?view=players" + "".join(f"&characters={c.pk}" for c in ids)
    body = page(login(game_master), "detail", club, hex_map.pk, query=q)
    assert "and 1 more" in body


@pytest.mark.story("UPRNUM")
def test_nothing_picked_opens_the_fold(login, club, hex_map, game_master, player_character):
    body = page(login(game_master), "detail", club, hex_map.pk, query="?view=players")
    assert '<details class="map-picker-fold" open>' in body
    assert "Showing: no characters" in body


@pytest.mark.story("UPRNUM")
def test_tile_page_puts_the_picker_after_actions_and_terrain(
    login, club, hex_map, tile_location, player, player_character, second_character
):
    record_visits(hex_map, 1, 0, [player_character])
    tile = hex_map.tiles.get(q=1, r=0)
    tile.terrain = "forest"
    tile.save()
    body = page(login(player), "tile", club, hex_map.pk, 1, 0)
    assert body.index("wm-toolbar") < body.index("Terrain:") < body.index('class="map-picker"')
