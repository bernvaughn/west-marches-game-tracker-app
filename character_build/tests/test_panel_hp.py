"""Tests of the Hit points section of the sheet."""

import pytest
from django.test import RequestFactory

from accounts.models import Membership
from character_build import hp_choices, numbers, panel_hp
from character_build.tests import hp_factories as factories
from core import request_memo

pytestmark = [pytest.mark.django_db, pytest.mark.story("U745")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


def test_the_section_counts_pending_levels_and_links(club, owner, player):
    fighter = factories.new_fighter(club, owner, level=5)
    ctx = panel_hp.context(_request(player), fighter)
    assert ctx["pending_count"] == 4
    assert ctx["choose_url"].endswith("/hit-points/")


def test_no_button_when_nothing_is_pending(club, owner, player):
    fighter = factories.new_fighter(club, owner, level=2)
    hp_choices.choose(fighter, [(fighter.class_option, 2, "fixed")], by=owner)
    assert panel_hp.context(_request(player), fighter)["choose_url"] == ""


def test_no_button_for_another_player(club, owner, other_player):
    fighter = factories.new_fighter(club, owner, level=3)
    assert panel_hp.context(_request(other_player), fighter)["choose_url"] == ""


def test_a_class_with_no_die_is_named(club, owner, player):
    fighter = factories.new_fighter(club, owner, level=3)
    fighter.class_option.hit_die = None
    fighter.class_option.save()
    ctx = panel_hp.context(_request(player), fighter)
    assert ctx["missing_die"] == ["Fighter"]


def test_a_hand_base_shows_one_line(club, owner, player):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    ctx = panel_hp.context(_request(player), fighter)
    assert ctx["hand_count"] == 3
    assert ctx["rows"] == []


def test_the_section_adds_no_query_once_the_numbers_are_warm(
    club, owner, player, django_assert_num_queries
):
    fighter = factories.new_fighter(club, owner, level=3)
    request = _request(player)
    token = request_memo._store.set({})
    try:
        numbers.sheet_numbers(fighter)
        panel_hp.context(request, fighter)
        with django_assert_num_queries(0):
            panel_hp.context(request, fighter)
    finally:
        request_memo._store.reset(token)
