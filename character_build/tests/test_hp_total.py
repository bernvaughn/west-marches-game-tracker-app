"""Tests for the worked max HP (stories U742, U743)."""

import pytest

from accounts.models import Membership
from character_build import build, numbers
from character_build.models import CharacterChoice
from character_build.tests import effect_factories
from character_build.tests import hp_factories as factories
from character_options.models import CharacterClass, OptionFeature
from player_characters import classes

pytestmark = [pytest.mark.django_db, pytest.mark.story("U742")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def total(character):
    return numbers.sheet_number(character, "max_hp")


def new_fighter(club, owner, level=1, con=14):
    fighter = factories.new_fighter(club, owner, level=level)
    fighter.constitution = con
    fighter.save()
    return fighter


def test_level_one_fighter_has_the_full_die_plus_con(club, owner):
    number = total(new_fighter(club, owner))
    assert number.total == 12
    assert number.base_kind == numbers.COMPUTED
    assert number.base.detail == "Fighter 1 (10), Con +2 x 1"


def test_pending_level_is_a_dash(club, owner):
    assert total(new_fighter(club, owner, level=5)).total is None


def test_class_without_a_die_is_a_dash(club, owner):
    fighter = new_fighter(club, owner)
    fighter.class_option.hit_die = None
    fighter.class_option.save()
    assert total(fighter).total is None


def test_blank_constitution_is_a_dash(club, owner):
    assert total(new_fighter(club, owner, con=None)).total is None


def test_each_level_gives_at_least_one(club, owner):
    wizard = CharacterClass.objects.create(club=club, name="Wizard", hit_die=6)
    character = factories._make(club, owner, "Tiny", 2, None, wizard)
    character.constitution = 1
    character.save()
    factories.hp_row(character, wizard, 2, "fixed", 4)
    assert total(character).total == 1 + 1


def test_hand_number_stays_with_blank_constitution(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    number = total(fighter)
    assert number.total == 28
    assert number.base_kind == numbers.HAND


def test_hand_number_adds_chosen_levels(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    fighter.constitution = 14
    fighter.save()
    classes.level_up(fighter, to_level=4, classes=[None], by=owner)
    factories.hp_row(fighter, fighter.class_option, 4, "fixed", 6, by=owner)
    number = total(fighter)
    assert number.total == 28 + 6 + 2
    assert number.base_kind == numbers.HAND
    assert "Fighter 4 (6)" in number.base.detail


def test_pending_level_adds_nothing_to_a_hand_number(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    fighter.constitution = 14
    fighter.save()
    classes.level_up(fighter, to_level=4, classes=[None], by=owner)
    number = total(fighter)
    assert number.total == 28
    assert "Fighter 4 not chosen yet" in number.base.detail


def test_old_per_level_effect_adds_for_new_levels_only(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    fighter.constitution = 14
    fighter.save()
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter.class_option,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    CharacterChoice.objects.create(
        character=fighter,
        feature=slot,
        slot=0,
        feat=effect_factories.tough(club),
        pre_automation=True,
    )
    classes.level_up(fighter, to_level=4, classes=[None], by=owner)
    factories.hp_row(fighter, fighter.class_option, 4, "fixed", 6, by=owner)
    assert total(fighter).total == 28 + 6 + 2 + 2


def test_preview_works(club, owner):
    fighter = new_fighter(club, owner)
    state = build.load_build(fighter)
    assert numbers.sheet_numbers(fighter, build=state)[("max_hp", "")].total == 12


def _con_pick(club, fighter):
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter.class_option,
        name="Con slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    feat = effect_factories._feat(
        club,
        "Con boost",
        [{"target": "ability", "key": "constitution", "amount": "fixed", "value": 2}],
    )
    CharacterChoice.objects.create(character=fighter, feature=slot, slot=0, feat=feat)


def test_constitution_pick_raises_a_computed_total_for_every_level(club, owner):
    fighter = new_fighter(club, owner, level=1, con=14)
    fighter.level = 3
    fighter.save()
    factories.hp_row(fighter, fighter.class_option, 2, "fixed", 6)
    factories.hp_row(fighter, fighter.class_option, 3, "fixed", 6)
    assert total(fighter).total == 12 + 8 + 8
    _con_pick(club, fighter)
    assert total(fighter).total == 13 + 9 + 9


def test_constitution_pick_raises_a_hand_total_for_every_level(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    fighter.constitution = 14
    fighter.save()
    _con_pick(club, fighter)
    assert total(fighter).total == 28 + 3
