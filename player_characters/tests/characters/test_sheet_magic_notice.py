"""Tests for the magic starting items notice on the character sheet (story U315)."""

import pytest
from bs4 import BeautifulSoup
from django.utils import timezone

from player_characters.tests.characters.test_sheet_magic_slots import (
    _make_character,
    _make_item,
    _make_slot,
    _make_template,
    detail_url,
    magic_step_url,
)
from starting_equipment.models import MagicItemRequest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U315")]

TEXT = "You have magic starting items to choose"


def _get(login, user, club, character):
    response = login(user).get(detail_url(club, character))
    assert response.status_code == 200
    return response.content.decode()


def _setup(club, player, **kw):
    character = _make_character(club, player, **kw)
    _make_template(club)
    return character


def test_notice_shows_before_step_opened(club, login, player):
    character = _setup(club, player)
    content = _get(login, player, club, character)
    assert TEXT in content
    soup = BeautifulSoup(content, "html.parser")
    link = soup.select_one(f'.wm-sheet-notice a[href="{magic_step_url(club, character)}"]')
    assert link is not None
    assert "Choose magic items" in link.get_text()


def test_notice_shows_after_decline(club, login, player):
    character = _setup(club, player)
    slot = _make_slot(character, state="open")
    declined = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=slot,
        name="Old",
        description="x",
        status=MagicItemRequest.Status.DECLINED,
    )
    slot.request = declined
    slot.save(update_fields=["request"])
    assert TEXT in _get(login, player, club, character)


def test_notice_shows_with_mixed_slots(club, login, player):
    character = _setup(club, player)
    item = _make_item(club, "Potion", "common")
    _make_slot(character, rarity="common", position=1, state="picked", item=item)
    _make_slot(character, rarity="uncommon", position=1, state="open")
    assert TEXT in _get(login, player, club, character)


def test_notice_hidden_when_all_picked(club, login, player):
    character = _setup(club, player)
    item = _make_item(club, "Potion", "common")
    _make_slot(character, state="picked", item=item)
    assert TEXT not in _get(login, player, club, character)


def test_notice_hidden_when_all_requested(club, login, player):
    character = _setup(club, player)
    slot = _make_slot(character, state="requested")
    request = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=slot,
        name="New",
        description="x",
        status=MagicItemRequest.Status.PENDING,
    )
    slot.request = request
    slot.save(update_fields=["request"])
    assert TEXT not in _get(login, player, club, character)


def test_notice_hidden_when_marked_done(club, login, player):
    character = _setup(club, player)
    _make_slot(character, state="open")
    character.starting_items_marked_done_at = timezone.now()
    character.save(update_fields=["starting_items_marked_done_at"])
    assert TEXT not in _get(login, player, club, character)


def test_notice_shows_for_gm_and_admin(club, login, player, game_master, club_admin):
    character = _setup(club, player)
    _make_slot(character, state="open")
    for user in (game_master, club_admin):
        assert TEXT in _get(login, user, club, character)


def test_notice_hidden_for_other_player(club, login, player, other_player):
    character = _setup(club, player)
    _make_slot(character, state="open")
    assert TEXT not in _get(login, other_player, club, character)


@pytest.mark.parametrize("flag", ["dead", "archived"])
def test_notice_hidden_for_dead_or_archived(club, login, player, flag):
    character = _setup(club, player, **{flag: True})
    _make_slot(character, state="open")
    assert TEXT not in _get(login, player, club, character)


def test_one_combined_notice_no_print_and_no_toolbar_icon(club, login, player):
    character = _setup(club, player)
    _make_slot(character, state="open")
    content = _get(login, player, club, character)
    soup = BeautifulSoup(content, "html.parser")
    notices = soup.select('.wm-sheet-notice[role="alert"]')
    assert len(notices) == 1
    assert "no-print" in notices[0]["class"]
    text = notices[0].get_text(" ", strip=True)
    assert "Inventory locked" in text
    assert "Choose magic items" in text
    assert content.count(f'href="{magic_step_url(club, character)}"') == 1
