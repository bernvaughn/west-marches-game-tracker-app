import pytest
from django.urls import reverse

from map.visibility import found_location_ids, location_reveal, visible_positions
from player_characters.models import Character

pytestmark = pytest.mark.story("U545")


def url(name, club, *args):
    return reverse(f"map:{name}", args=[club.slug, *args])


@pytest.fixture
def revealed(tile_location):
    tile_location.revealed_to_club = True
    tile_location.save()
    return tile_location


def test_visible_positions_hold_revealed_tile(hex_map, revealed, player_character):
    assert (1, 0) in visible_positions(hex_map, [player_character])


def test_visible_positions_lack_unrevealed_tile(hex_map, tile_location, player_character):
    assert (1, 0) not in visible_positions(hex_map, [player_character])


def test_location_reveal_found_without_visits(hex_map, revealed, player_character):
    for picked in ([player_character], []):
        view = {"visible": visible_positions(hex_map, picked), "picked": picked}
        reveal = location_reveal(hex_map, view)
        assert revealed.pk in reveal["found"]
        assert revealed.pk not in reveal["placeholders"]


def test_editor_view_unchanged(hex_map, revealed):
    assert location_reveal(hex_map, {"visible": None, "picked": []}) is None


def test_player_sees_tile_and_map(login, club, hex_map, revealed, player, player_character):
    c = login(player)
    resp = c.get(url("tile", club, hex_map.pk, 1, 0))
    assert resp.status_code == 200
    assert "Old Watchtower" in resp.content.decode()
    resp = c.get(url("detail", club, hex_map.pk))
    cell = {(x["q"], x["r"]): x for x in resp.context["cells"]}[(1, 0)]
    assert cell["symbol"] == "T"


def test_unrevealed_tile_hidden(login, club, hex_map, tile_location, player, player_character):
    c = login(player)
    assert c.get(url("tile", club, hex_map.pk, 1, 0)).status_code == 404


def test_found_ids_scoped_to_club(revealed, player_character, other_club, other_club_member):
    assert revealed.pk in found_location_ids([player_character])
    from accounts.models import Membership

    owner = Membership.objects.get(user=other_club_member, club=other_club)
    foreign = Character.objects.create(club=other_club, owner=owner, name="Zed")
    assert revealed.pk not in found_location_ids([foreign])


def test_other_club_gets_404(login, club, hex_map, revealed, other_club_member):
    c = login(other_club_member)
    assert c.get(url("detail", club, hex_map.pk)).status_code in (403, 404)


def test_request_credit_for_revealed_undiscovered(
    login, club, hex_map, tile_location, player, player_character
):
    c = login(player)
    u = url("request_credit", club, "discovered", tile_location.pk)
    assert c.get(u).status_code == 404
    tile_location.revealed_to_club = True
    tile_location.save()
    assert c.get(u).status_code == 200


def test_gm_ticks_and_unticks(login, club, tile_location, game_master):
    c = login(game_master)
    u = url("location_edit", club, tile_location.pk)
    c.post(u, {"name": "Old Watchtower", "revealed_to_club": "on"})
    tile_location.refresh_from_db()
    assert tile_location.revealed_to_club is True
    c.post(u, {"name": "Old Watchtower"})
    tile_location.refresh_from_db()
    assert tile_location.revealed_to_club is False


def test_player_cannot_change(login, club, tile_location, player):
    c = login(player)
    c.post(url("location_edit", club, tile_location.pk), {"name": "X", "revealed_to_club": "on"})
    tile_location.refresh_from_db()
    assert tile_location.revealed_to_club is False
