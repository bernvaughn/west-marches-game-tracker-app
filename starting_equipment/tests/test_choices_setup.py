"""Tests for the starting gear choices page as a setup step."""

# ruff: noqa: F811

import re

import pytest

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerEntry
from player_characters import setup
from player_characters.models import Character
from starting_equipment.tests.test_choices import (  # noqa: F401
    active_template,
    bg_option_acolyte,
    character_with_choices,
    choices_url,
    class_option_fighter,
    make_class_entry,
    make_class_line,
    reveal_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U805")]


def _open(character):
    character.setup_open = True
    character.save(update_fields=["setup_open"])


@pytest.fixture
def fixed_gear_character(club, player, active_template, class_option_fighter):
    """A character whose template has only fixed gear: nothing to choose."""
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    entry = make_class_entry(active_template, class_option=class_option_fighter, coins_cp=500)
    make_class_line(entry, rope, quantity=2)
    owner, _ = Membership.objects.get_or_create(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=owner,
        name="Fixed Gear",
        char_class="Fighter",
        class_option=class_option_fighter,
        level=1,
    )


def test_choices_page_has_one_h1_and_house_cards(login, player, club, character_with_choices):
    html = login(player).get(choices_url(club, character_with_choices)).content.decode()
    assert len(re.findall(r"<h1\b", html)) == 1
    assert "wm-sheet" not in html
    assert "Confirm choices" in html
    assert "Cancel" in html
    assert "wm-setup-progress" not in html


def test_in_setup_shows_strip_and_continue(login, player, club, character_with_choices):
    _open(character_with_choices)
    html = login(player).get(choices_url(club, character_with_choices)).content.decode()
    assert "Save and continue" in html
    assert "Skip for now" in html
    assert "Starting gear" in html


def test_gm_viewer_sees_strip(login, club, game_master, character_with_choices):
    _open(character_with_choices)
    html = login(game_master).get(choices_url(club, character_with_choices)).content.decode()
    assert "Save and continue" in html


def test_claim_mode_get_shows_gear_list(login, player, club, fixed_gear_character):
    response = login(player).get(choices_url(club, fixed_gear_character))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Rope" in html
    assert "Claim gear" in html


def test_claim_mode_post_grants_and_goes_to_reveal(login, player, club, fixed_gear_character):
    _open(fixed_gear_character)
    response = login(player).post(choices_url(club, fixed_gear_character))
    assert response.status_code == 302
    assert response.url == reveal_url(club, fixed_gear_character)
    assert LedgerEntry.objects.filter(character=fixed_gear_character).count() == 1


def test_nothing_to_grant_in_setup_moves_on(
    login, player, club, active_template, class_option_fighter
):
    owner, _ = Membership.objects.get_or_create(user=player, club=club)
    character = Character.objects.create(
        club=club,
        owner=owner,
        name="Nothing",
        char_class="Fighter",
        class_option=class_option_fighter,
        level=1,
        setup_open=True,
    )
    response = login(player).get(choices_url(club, character))
    assert response.status_code == 302
    assert response.url == setup.step_after(character, "gear").url


def test_already_claimed_in_setup_moves_on(login, player, club, character_with_choices):
    character_with_choices.starting_equipment_claimed = True
    character_with_choices.save(update_fields=["starting_equipment_claimed"])
    _open(character_with_choices)
    response = login(player).get(choices_url(club, character_with_choices))
    assert response.status_code == 302
