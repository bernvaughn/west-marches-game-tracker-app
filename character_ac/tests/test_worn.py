import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from character_ac import ac, worn
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build import numbers
from core import request_memo

pytestmark = [pytest.mark.django_db, pytest.mark.story("U726")]


def test_no_marks_is_hand_and_empty(character):
    state = worn.worn_state(character)
    assert (state.armor, state.shield, state.bonuses, state.method) == (False, False, (), "hand")
    character.armor_class = 15
    assert worn.loader(character, None) is None
    character.armor_class = None
    assert worn.loader(character, None) == state


def test_unsaved_character_runs_no_query(club, django_assert_num_queries):
    from player_characters.models import Character

    with django_assert_num_queries(0):
        assert worn.worn_state(Character(club=club)).armor is False


def test_only_held_items_count(club, character):
    plate = make_armor(club, "Plate", 18, "none")
    shield = make_shield(club)
    mark(character, plate, "armor")
    mark(character, shield, "shield")
    give(character, plate)
    state = worn.worn_state(character)
    assert state.armor and not state.shield
    assert state.armor_item == plate
    assert len(state.marks) == 2
    assert state.is_held(plate.pk) and not state.is_held(shield.pk)
    assert state.without_shield().shield is False


def test_bonus_items_are_listed_in_mark_order(club, character):
    ring, cloak = make_shield(club, "Ring", 1), make_shield(club, "Cloak", 2)
    for it in (ring, cloak):
        give(character, it)
        mark(character, it, "bonus")
    assert worn.worn_state(character).bonuses == (ring, cloak)


def test_loader_gives_state_only_when_worked(club, character):
    character.armor_class = 15
    set_method(character, "worked")
    assert worn.loader(character, None).method == "worked"
    set_method(character, "hand")
    character.armor_class = 15
    assert worn.loader(character, None) is None


def test_worn_state_is_memoised(club, character):
    mark(character, make_armor(club, "Plate", 18, "none"), "armor")
    token = request_memo._store.set({})
    try:
        worn.worn_state(character)
        with CaptureQueriesContext(connection) as ctx:
            worn.worn_state(character)
        assert len(ctx) == 0
    finally:
        request_memo._store.reset(token)


def test_ac_stubs_keep_the_hand_number(character):
    character.armor_class = 15
    character.save()
    assert numbers.sheet_number(character, "ac").total == 15
    assert numbers.sheet_number(character, "ac").base.label == numbers.BY_HAND
    assert ac.worn_loader(character, None) is None


@pytest.mark.story("U717")
def test_preload_worn_matches_worn_state(club, character):
    plate = make_armor(club, "Plate", 18, "none")
    shield = make_shield(club)
    give(character, plate)
    mark(character, plate, "armor")
    mark(character, shield, "shield")
    set_method(character, "worked")
    expected = worn._compute(character)
    token = request_memo._store.set({})
    try:
        worn.preload_worn([character])
        with CaptureQueriesContext(connection) as ctx:
            got = worn.worn_state(character)
        assert len(ctx) == 0
        assert got == expected
    finally:
        request_memo._store.reset(token)


@pytest.mark.story("U717")
def test_preload_worn_does_nothing_outside_a_memo(character, django_assert_num_queries):
    with django_assert_num_queries(0):
        worn.preload_worn([character])
