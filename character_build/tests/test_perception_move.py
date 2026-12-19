"""The move of a stored Perception bonus into the passive Perception adjustment."""

import pytest
from django.utils import timezone

from character_build import numbers, perception_move
from character_build.models import CharacterChoice, NumberAdjustment, NumberAdjustmentChange
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, OptionFeature
from player_characters.models import Character

pytestmark = [pytest.mark.story("U714"), pytest.mark.django_db]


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
    character.level = 1
    character.wisdom = 10
    character.perception_bonus = 5
    character.save()
    character.slot_feature = slot
    return character


def total(character):
    return numbers.sheet_number(character, "passive_perception").total


def adjustment(character):
    return NumberAdjustment.objects.filter(character=character, target="passive_perception")


def history(character):
    return list(NumberAdjustmentChange.objects.filter(character=character))


def test_a_bonus_the_worked_value_lacks_becomes_an_adjustment(hero):
    assert total(hero) == 10
    assert perception_move.move_stored_bonus(hero) == 5
    row = adjustment(hero).get()
    assert (row.amount, row.note, row.by) == (5, perception_move.NOTE, None)
    assert total(hero) == 15
    (change,) = history(hero)
    assert (change.action, change.new_amount, change.by) == ("set", 5, None)


def test_a_bonus_that_matches_moves_nothing(hero):
    Character.objects.filter(pk=hero.pk).update(perception_bonus=0)
    hero.refresh_from_db()
    assert perception_move.move_stored_bonus(hero) == 0
    assert not adjustment(hero).exists()
    assert history(hero) == []


def test_a_blank_bonus_moves_nothing(hero):
    Character.objects.filter(pk=hero.pk).update(perception_bonus=None)
    hero.refresh_from_db()
    assert perception_move.move_stored_bonus(hero) is None
    assert history(hero) == []


def test_a_blank_wisdom_moves_nothing(hero):
    Character.objects.filter(pk=hero.pk).update(wisdom=None)
    hero.refresh_from_db()
    assert perception_move.move_stored_bonus(hero) is None
    assert not adjustment(hero).exists()
    assert perception_move.move_all()["skipped_blank"] == 1


def test_an_existing_adjustment_that_cancels_is_cleared(hero):
    NumberAdjustment.objects.create(character=hero, target="passive_perception", amount=2)
    Character.objects.filter(pk=hero.pk).update(perception_bonus=-2)
    hero.refresh_from_db()
    assert perception_move.move_stored_bonus(hero) == -2
    assert not adjustment(hero).exists()
    assert history(hero)[-1].action == "cleared"
    assert total(hero) == 10


def test_an_existing_adjustment_changes_by_the_delta(hero):
    NumberAdjustment.objects.create(character=hero, target="passive_perception", amount=1)
    Character.objects.filter(pk=hero.pk).update(perception_bonus=3)
    hero.refresh_from_db()
    assert perception_move.move_stored_bonus(hero) == 3
    assert adjustment(hero).get().amount == 4
    assert total(hero) == 14
    assert history(hero)[-1].action == "changed"


def test_an_older_pick_is_absorbed_by_the_delta(club, hero):
    CharacterChoice.objects.create(
        character=hero,
        feature=hero.slot_feature,
        slot=0,
        feat=factories.observant(club),
        pre_automation=True,
    )
    Character.objects.filter(pk=hero.pk).update(perception_bonus=8)
    hero.refresh_from_db()
    assert total(hero) == 15
    assert perception_move.move_stored_bonus(hero) == 3
    assert adjustment(hero).get().amount == 3
    assert total(hero) == 18


def test_move_all_counts_and_is_repeatable(club, hero):
    other = Character.objects.create(
        club=club, owner=hero.owner, name="Gone", level=1, wisdom=10, perception_bonus=0
    )
    archived = Character.objects.create(
        club=club,
        owner=hero.owner,
        name="Old",
        level=1,
        wisdom=10,
        perception_bonus=2,
        archived_at=timezone.now(),
    )
    counts = perception_move.move_all()
    assert counts == {"moved": 2, "unchanged": 1, "skipped_blank": 0, "skipped_range": 0}
    assert total(archived) == 12
    assert total(other) == 10
    again = perception_move.move_all()
    assert again["moved"] == 0
    assert len(history(hero)) == 1


def test_the_move_does_not_read_hit_point_rows(hero, monkeypatch):
    """Migration 0004 runs this before the hit point table exists."""
    from character_build import build

    def boom(*args, **kwargs):
        raise AssertionError("hit point rows were read")

    monkeypatch.setattr(build.HitPointLevel, "objects", type("M", (), {"filter": boom})())
    assert perception_move.move_stored_bonus(hero) == 5


def test_move_all_with_blank_wisdom_does_not_read_hit_point_rows(hero, monkeypatch):
    """A blank passive Perception takes the skipped branch of move_all."""
    from character_build import build

    def boom(*args, **kwargs):
        raise AssertionError("hit point rows were read")

    monkeypatch.setattr(build.HitPointLevel, "objects", type("M", (), {"filter": boom})())
    hero.wisdom = None
    hero.save()
    assert perception_move.move_all()["skipped_blank"] == 1
