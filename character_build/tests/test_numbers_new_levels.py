"""Tests for ``numbers.Base.new_levels``: per-level effects on a hand number."""

import pytest

from character_build import build, numbers
from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.django_db, pytest.mark.story("U743")]


@pytest.fixture
def hero(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter", hit_die=10)
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    character.class_option = fighter
    character.level = 5
    character.max_hp = 40
    character.save()
    CharacterChoice.objects.create(
        character=character,
        feature=slot,
        slot=0,
        feat=factories.tough(club),
        pre_automation=True,
    )
    character.fighter = fighter
    return character


def hp(character, provider):
    state = build.load_build(character)
    result = numbers._compute(state, {"max_hp": (provider, numbers.HAND)})
    return result[("max_hp", "")]


def test_per_level_effect_adds_for_new_levels_only(hero):
    def provider(ctx, key):
        return numbers.Base(
            value=40, label="Entered by hand", detail="Hand", new_levels={hero.fighter.pk: 2}
        )

    number = hp(hero, provider)
    assert number.total == 44
    assert number.base.detail == "Hand"
    line = number.effects[0]
    assert line.counted and line.amount == 4
    assert line.detail == "For 2 levels after the hand-entered number"


def test_without_new_levels_the_effect_stays_in_the_hand_number(hero):
    number = hp(hero, lambda ctx, key: numbers.Base(value=40, label="Entered by hand"))
    assert number.total == 40
    assert not number.effects[0].counted
    assert number.effects[0].detail == numbers.IN_HAND_NUMBER


def test_zero_new_levels_add_nothing(hero):
    number = hp(
        hero,
        lambda ctx, key: numbers.Base(value=40, label="x", new_levels={hero.fighter.pk: 0}),
    )
    assert number.total == 40


def test_an_old_pair_provider_still_works(hero):
    number = hp(hero, lambda ctx, key: (40, "Entered by hand"))
    assert number.total == 40
    assert number.effects[0].detail == numbers.IN_HAND_NUMBER
