"""Tests for the held armour and shield that a character does not wear (story U1129)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership
from character_ac import unworn
from character_ac.models import UnwornGearDismissal
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from core import request_memo
from items.models import Item
from items.services import delete_or_retire
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1129")]


@pytest.fixture(autouse=True)
def worked(character):
    set_method(character, "worked")


@pytest.fixture
def other_character(club, other_player):
    owner = Membership.objects.get(user=other_player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Bryn")


class memo_on:
    """Hold a request memo open, as a GET request does."""

    def __enter__(self):
        self.token = request_memo._store.set({})

    def __exit__(self, *exc):
        request_memo._store.reset(self.token)


def test_armour_only(club, character):
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(character, chain)
    gear = unworn.unworn_gear(character)
    assert gear.armor == chain and gear.shield is None
    assert unworn.notice_text(gear) == "You have Chain Mail but are not wearing armour."


def test_armour_and_shield(club, character):
    give(character, make_armor(club, "Chain Mail", 16, "none"))
    give(character, make_shield(club))
    gear = unworn.unworn_gear(character)
    assert gear.shield.name == "Shield"
    assert unworn.notice_text(gear) == "You have Chain Mail but are not wearing it or your Shield."


def test_highest_base_ac_wins(club, character):
    give(character, make_armor(club, "Leather", 11, "full"))
    plate = make_armor(club, "Plate", 18, "none")
    give(character, plate)
    assert unworn.unworn_gear(character).armor == plate


def test_other_bonus_items_never_prompt(club, character):
    give(character, Item.objects.create(club=club, name="Ring of Protection", ac_bonus=1))
    assert not unworn.unworn_gear(character)


def test_worn_armour_clears_armour_and_not_held_is_ignored(club, character):
    chain = make_armor(club, "Chain Mail", 16, "none")
    leather = make_armor(club, "Leather", 11, "full")
    give(character, chain)
    give(character, leather)
    mark(character, leather, "armor")
    assert not unworn.unworn_gear(character)
    make_armor(club, "Plate", 18, "none")
    assert not unworn.unworn_gear(character)


def test_worn_shield_is_not_suggested(club, character):
    shield = make_shield(club)
    give(character, shield)
    mark(character, shield, "shield")
    assert not unworn.unworn_gear(character)


def test_dismissed_hidden_and_new_armour_shows(club, character):
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(character, chain)
    unworn.dismiss(character, [chain], None)
    unworn.dismiss(character, [chain], None)
    assert UnwornGearDismissal.objects.count() == 1
    assert not unworn.unworn_gear(character)
    plate = make_armor(club, "Plate", 18, "none")
    give(character, plate)
    assert unworn.unworn_gear(character).armor == plate


def test_hand_ac_gives_nothing(club, character):
    set_method(character, "hand")
    character.armor_class = 15
    character.save()
    give(character, make_armor(club, "Chain Mail", 16, "none"))
    assert not unworn.unworn_gear(character)


def test_unworn_for_matches_unworn_gear(club, character, other_character):
    set_method(other_character, "worked")
    give(character, make_armor(club, "Chain Mail", 16, "none"))
    give(character, make_shield(club))
    with memo_on():
        bulk = unworn.unworn_for([character, other_character])
    assert bulk[character.pk] == unworn.unworn_gear(character)
    assert not bulk[other_character.pk]


def test_unworn_for_query_count_is_bounded(club, character, other_character):
    give(character, make_armor(club, "Chain Mail", 16, "none"))
    give(other_character, make_armor(club, "Plate", 18, "none"))
    with memo_on(), CaptureQueriesContext(connection) as queries:
        unworn.unworn_for([character, other_character])
    assert len(queries) <= 6


def test_retiring_a_dismissed_item_works(club, character):
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(character, chain)
    unworn.dismiss(character, [chain], None)
    assert delete_or_retire(chain) is False
    chain.refresh_from_db()
    assert chain.retired
