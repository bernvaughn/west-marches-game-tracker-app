"""Tests for the hit point rows of the ready card (story U742)."""

import pytest

from accounts.models import Membership
from accounts.tests.test_dashboard_ready import _ready_result
from character_build.tests import hp_factories as factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U742")]


def keys(club, player, character):
    return {r["key"] for r in _ready_result(club, player, character)["rows"]}


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def test_row_shows_while_a_level_is_pending(club, player, owner):
    fighter = factories.new_fighter(club, owner, level=3)
    result = _ready_result(club, player, fighter)
    row = next(r for r in result["rows"] if r["key"] == "hit_points")
    assert row["label"] == "Choose hit points"
    assert row["detail"] == "Fighter 2, Fighter 3"


def test_row_is_hidden_without_pending_levels(club, player, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    assert "hit_points" not in keys(club, player, fighter)


def test_row_is_hidden_when_the_character_cannot_act(club, player, owner):
    fighter = factories.new_fighter(club, owner, level=3)
    from django.utils import timezone

    fighter.died_on = timezone.localdate()
    fighter.save()
    assert "hit_points" not in keys(club, player, fighter)


def test_hp_leaves_the_stats_row_when_every_class_has_a_die(club, player, owner):
    fighter = factories.new_fighter(club, owner, level=1)
    result = _ready_result(club, player, fighter)
    row = next(r for r in result["rows"] if r["key"] == "info_stats")
    assert "HP" not in row["detail"]


def test_hp_stays_in_the_stats_row_without_a_die(club, player, owner):
    fighter = factories.new_fighter(club, owner, level=1)
    fighter.class_option.hit_die = None
    fighter.class_option.save()
    result = _ready_result(club, player, fighter)
    row = next(r for r in result["rows"] if r["key"] == "info_stats")
    assert "HP" in row["detail"]
