"""Carrying capacity uses the worked Strength."""

import pytest

from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, OptionFeature
from player_characters.carrying import carrying_capacity, default_capacity

pytestmark = [pytest.mark.django_db, pytest.mark.story("U625")]


@pytest.fixture
def hero(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    character.class_option = fighter
    character.level = 3
    character.strength = 10
    character.save()
    feat = factories._feat(
        club,
        "Strong",
        [{"target": "ability", "key": "strength", "amount": "fixed", "value": 2}],
    )
    CharacterChoice.objects.create(
        character=character, feature=slot, slot=0, feat=feat, pre_automation=False
    )
    return character


def test_default_capacity_is_fifteen_times_the_worked_strength(hero):
    assert default_capacity(hero) == 12 * 15 * 100
    assert carrying_capacity(hero) == 12 * 15 * 100


def test_the_override_wins(hero):
    hero.carrying_capacity_lb = 200
    assert carrying_capacity(hero) == 20000


def test_a_blank_strength_gives_no_capacity(hero):
    hero.strength = None
    assert default_capacity(hero) is None
