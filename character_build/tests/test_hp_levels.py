"""Tests for the level change hook (story U744)."""

import pytest

from accounts.models import Membership
from character_build.models import HitPointChange, HitPointLevel
from character_build.tests import hp_factories as factories
from player_characters import classes
from player_characters.models import CharacterLevelChange

pytestmark = [pytest.mark.django_db, pytest.mark.story("U744")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def test_level_up_writes_hand_rows(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    classes.level_up(fighter, to_level=4, classes=[None], by=owner)
    rows = HitPointLevel.objects.filter(character=fighter)
    assert sorted(r.class_level for r in rows) == [2, 3]
    assert {r.method for r in rows} == {"hand"}


def test_correction_removes_levels_with_history(club, owner):
    fighter = factories.hand_fighter(club, owner, level=5, max_hp=40)
    classes.level_up(fighter, to_level=6, classes=[None], by=owner)
    factories.hp_row(fighter, fighter.class_option, 6, "fixed", 6)
    classes.set_class_levels(fighter, {None: 3}, by=owner, note="Miscounted")
    assert sorted(
        HitPointLevel.objects.filter(character=fighter).values_list("class_level", flat=True)
    ) == [2, 3]
    removed = HitPointChange.objects.filter(character=fighter, action="removed")
    assert sorted(r.class_level for r in removed) == [4, 5, 6]
    assert {r.note for r in removed} == {"Miscounted"}
    assert CharacterLevelChange.objects.filter(character=fighter).exists()


def test_removed_class_deletes_its_rows(club, owner):
    fighter = factories.fighter_wizard(club, owner)
    wizard = fighter.added_classes.get().character_class
    factories.hp_row(fighter, wizard, 1, "fixed", 4)
    factories.hp_row(fighter, wizard, 2, "fixed", 4)
    classes.set_class_levels(fighter, {wizard.pk: 0}, by=owner)
    assert not HitPointLevel.objects.filter(character=fighter, character_class=wizard).exists()
    assert HitPointChange.objects.filter(character=fighter, character_class=wizard).count() == 2


def test_blank_max_hp_writes_no_rows(club, owner):
    fighter = factories.new_fighter(club, owner, level=3)
    classes.level_up(fighter, to_level=4, classes=[None], by=owner)
    assert not HitPointLevel.objects.filter(character=fighter).exists()
