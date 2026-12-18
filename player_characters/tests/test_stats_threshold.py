"""Stats boards wait for enough data (U637)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character
from player_characters.stats.registry import cards_for, discover
from player_characters.stats.threshold import WAITING, enough_data
from player_characters.stats.viewer import Viewer

pytestmark = [pytest.mark.story("U637"), pytest.mark.django_db]

BOARDS = {
    "coins_richest",
    "coins_poorest",
    "item_value",
    "hoard",
    "junk_for_sale",
    "species",
    "class",
    "pair",
    "levels",
    "wealth_by_level",
}


def test_enough_data_rule():
    assert not enough_data([])
    assert not enough_data([1, 2])
    assert not enough_data([1, 1, 1])
    assert enough_data([1, 1, 2])


def test_waiting_table_covers_the_ten_boards_only():
    assert set(WAITING) == BOARDS
    assert all(w.text for w in WAITING.values())


def _chars(club, owner, rows):
    for name, species, klass, level in rows:
        Character.objects.create(
            club=club, owner=owner, name=name, species=species, char_class=klass, level=level
        )


def _page(client, club):
    return client.get(reverse("characters:stats", args=[club.slug])).content.decode()


def test_four_different_characters_wait_on_count_boards(client, club, player, login):
    owner = Membership.objects.get(user=player, club=club)
    _chars(
        club,
        owner,
        [
            ("A", "Elf", "Wizard", 1),
            ("B", "Dwarf", "Fighter", 2),
            ("C", "Human", "Rogue", 3),
            ("D", "Tiefling", "Cleric", 4),
        ],
    )
    html = _page(login(player), club)
    for key in ("species", "class", "pair"):
        assert WAITING[key].text in html
    assert WAITING["levels"].text not in html
    assert "Level 4" in html


def test_species_board_shows_rows_with_enough_data(client, club, player, login):
    owner = Membership.objects.get(user=player, club=club)
    _chars(
        club,
        owner,
        [
            ("A", "Elf", "Wizard", 1),
            ("B", "Elf", "Fighter", 1),
            ("C", "Elf", "Rogue", 1),
            ("D", "Dwarf", "Cleric", 1),
            ("E", "Human", "Cleric", 1),
        ],
    )
    html = _page(login(player), club)
    assert WAITING["species"].text not in html
    assert "Elf" in html


def test_wealth_waits_instead_of_no_data(client, club, player, login):
    owner = Membership.objects.get(user=player, club=club)
    _chars(club, owner, [(f"C{n}", "Elf", "Wizard", n) for n in (1, 2, 3)])
    html = _page(login(player), club)
    assert WAITING["wealth_by_level"].text in html
    assert "No data." not in html


def test_cards_for_keeps_waiting_card_for_game_master(club, game_master):
    viewer = Viewer(sees_amounts=True, is_staff=True)
    result = cards_for(club, viewer, discover())
    poorest = next(r for r in result if r["card"].key == "coins_poorest")
    assert poorest["data"]["waiting"] == WAITING["coins_poorest"].text
