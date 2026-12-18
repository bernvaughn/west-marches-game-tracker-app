"""Tests for picks with parts: validation, preview, pending parts and the models."""

import importlib

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from character_build import build, numbers
from character_build.models import (
    CharacterChoice,
    NumberAdjustment,
    NumberAdjustmentChange,
)
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import grant, hero, pick  # noqa: F401

SWITCH = "U624"
EFFECTS = "U623"
ADJUST = "U626"


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_validate_parts_refuses_a_score_past_the_cap(club, hero):  # noqa: F811
    hero.strength = 19
    hero.save()
    asi = factories.asi_feat(club)
    with pytest.raises(ValidationError) as caught:
        numbers.validate_parts(hero, asi, {"e1": ["strength", "strength"]})
    assert "Strength would pass 20" in caught.value.messages[0]
    assert numbers.validate_parts(hero, asi, {"e1": ["strength", "dexterity"]}) == {
        "e1": ["strength", "dexterity"]
    }


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_validate_parts_ignores_the_picks_own_lines(club, hero):  # noqa: F811
    hero.strength = 18
    hero.save()
    asi = factories.asi_feat(club)
    pick(hero, asi, parts={"e1": ["strength", "strength"]})
    assert numbers.validate_parts(hero, asi, {"e1": ["strength", "strength"]})


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
@pytest.mark.parametrize(
    "parts",
    [{}, {"e1": ["strength"]}, {"e1": ["nope", "strength"]}, {"e1": ["a"], "zz": []}],
)
def test_validate_parts_refuses_bad_parts(club, hero, parts):  # noqa: F811
    with pytest.raises(ValidationError):
        numbers.validate_parts(hero, factories.asi_feat(club), parts)


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_validate_parts_skips_the_cap_for_a_blank_score(club, hero):  # noqa: F811
    hero.strength = None
    hero.save()
    asi = factories.asi_feat(club)
    assert numbers.validate_parts(hero, asi, {"e1": ["strength", "strength"]})


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_preview_lists_the_numbers_that_move_and_writes_nothing(club, hero):  # noqa: F811
    asi = factories.asi_feat(club)
    changes = numbers.preview(hero, hero.slot_feature, 0, asi, {"e1": ["strength", "dexterity"]})
    got = {c.label: (c.before, c.after) for c in changes}
    assert got["Strength"] == (18, 19) and got["Dexterity"] == (14, 15)
    assert not CharacterChoice.objects.exists()
    changes = numbers.preview(hero, hero.slot_feature, 0, factories.tough(club))
    assert [(c.label, c.before, c.after) for c in changes] == [("Max HP", 20, 26)]


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_preview_of_a_feature_without_a_choice_kind(club, hero):  # noqa: F811
    feature = grant(
        club,
        hero,
        [
            {
                "target": "skill",
                "key": "choice",
                "choose": {"count": 1, "from": ["stealth", "arcana"], "same_max": 1},
                "amount": "fixed",
                "value": 2,
            }
        ],
    )
    changes = numbers.preview(hero, feature, 0, None, {"e1": ["stealth"]})
    assert [(c.label, c.before, c.after) for c in changes] == [("Stealth", 2, 4)]


@pytest.mark.django_db
@pytest.mark.story(SWITCH)
def test_a_granted_choice_on_a_hand_number_is_not_pending(club, hero):  # noqa: F811
    grant(club, hero, _choice("ability"))
    assert build.pending_parts(hero) == []


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_granted_skill_choice_is_pending_until_parts_are_set(club, hero):  # noqa: F811
    feature = grant(club, hero, _choice("skill", amount="proficient"))
    got = build.pending_parts(hero)
    assert [(p.feature, p.slot, p.source, p.effect_ids) for p in got] == [
        (feature, 0, feature, ("e1",))
    ]
    CharacterChoice.objects.create(
        character=hero, feature=feature, slot=0, parts={"e1": ["stealth"]}
    )
    assert build.pending_parts(hero) == []
    assert build.proficiencies(hero).skills["stealth"].sources == ("Granted",)


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_new_pick_without_parts_is_pending(club, hero):  # noqa: F811
    asi = factories.asi_feat(club)
    chosen = pick(hero, asi)
    got = build.pending_parts(hero)
    assert [(p.feature, p.source) for p in got] == [(hero.slot_feature, asi)]
    chosen.parts = {"e1": ["strength", "strength"]}
    chosen.save()
    assert build.pending_parts(hero) == []


@pytest.mark.django_db
@pytest.mark.story(SWITCH)
def test_an_old_pick_without_parts_is_not_pending(club, hero):  # noqa: F811
    pick(hero, factories.asi_feat(club), pre=True)
    assert build.pending_parts(hero) == []


def _choice(target, amount="fixed"):
    return [
        {
            "target": target,
            "key": "choice",
            "choose": {"count": 1, "from": [], "same_max": 1},
            "amount": amount,
            "value": 0 if amount == "proficient" else 1,
        }
    ]


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_parts_only_row_is_allowed_and_a_double_value_is_not(club, hero):  # noqa: F811
    feature = grant(club, hero, [])
    CharacterChoice.objects.create(character=hero, feature=feature, slot=0, parts={"e1": []})
    with pytest.raises(IntegrityError), transaction.atomic():
        CharacterChoice.objects.create(
            character=hero,
            feature=hero.slot_feature,
            slot=0,
            skill="arcana",
            feat=factories.tough(club),
        )


@pytest.mark.django_db
@pytest.mark.story(SWITCH)
def test_the_migration_marks_every_old_pick(club, hero):  # noqa: F811
    old = pick(hero, factories.tough(club))
    migration = importlib.import_module("character_build.migrations.0003_parts_and_adjustments")
    migration.mark_existing_picks(apps, None)
    old.refresh_from_db()
    assert old.pre_automation is True


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_adjustment_rules(hero):  # noqa: F811
    good = NumberAdjustment(
        character=hero, target="skill", key="stealth", amount=-2, note="Cursed boots"
    )
    good.full_clean()
    good.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        NumberAdjustment.objects.create(
            character=hero, target="skill", key="stealth", amount=1, note="x"
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        NumberAdjustment.objects.create(character=hero, target="ac", amount=0, note="x")
    bad = [
        {"target": "nope", "amount": 1, "note": "x"},
        {"target": "skill", "key": "nope", "amount": 1, "note": "x"},
        {"target": "ac", "key": "x", "amount": 1, "note": "x"},
        {"target": "ac", "amount": 100, "note": "x"},
        {"target": "ac", "amount": 0, "note": "x"},
        {"target": "ac", "amount": 1, "note": ""},
        {"target": "ac", "amount": 1, "note": "x" * 201},
    ]
    for fields in bad:
        with pytest.raises(ValidationError):
            NumberAdjustment(character=hero, **fields).clean()


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_adjustment_history_is_append_only(hero):  # noqa: F811
    row = NumberAdjustmentChange.objects.create(
        character=hero, target="ac", action="set", new_amount=1, note="x"
    )
    row.note = "y"
    with pytest.raises(Exception):  # noqa: B017
        row.save()


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_the_build_loads_adjustments(hero):  # noqa: F811
    NumberAdjustment.objects.create(character=hero, target="ac", amount=1, note="x")
    state = build.load_build(hero)
    assert state.adjustments[("ac", "")].amount == 1
