# ruff: noqa: F811
"""Tests for the ability base: hand versus computed by the character's method."""

import pytest

from character_build import numbers
from character_build.tests import effect_factories as factories
from character_build.tests.ability_factories import KEYS, assigned
from character_build.tests.test_numbers import hero, number, pick  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.story("U713")]


def test_a_blank_method_keeps_the_hand_base(club, hero):
    pick(hero, factories.asi_feat(club), pre=True, parts={"e1": ["strength", "strength"]})
    got = number(hero, "ability", "strength")
    assert got.base_kind == "hand" and numbers.base_kind("ability", hero) == "hand"
    assert got.base.label == "Entered by hand"
    assert got.total == 18
    assert got.effects[0].detail == "In the hand-entered number"


def test_a_method_counts_every_effect_and_names_itself(club, hero):
    pick(hero, factories.asi_feat(club), pre=True, parts={"e1": ["strength", "strength"]})
    assigned(hero, method="array", scores=dict(zip(KEYS, (15, 14, 13, 12, 10, 8), strict=True)))
    got = number(hero, "ability", "strength")
    assert got.base_kind == "computed" and got.base.label == "Standard array"
    assert got.total == 17
    assert got.effects[0].counted


def test_other_targets_keep_their_registered_kind(hero):
    assert numbers.base_kind("max_hp", hero) == "hand"
    assert numbers.base_kind("save", hero) == "computed"


def test_a_pending_choice_waits_for_a_method(club, hero):
    from character_build import build

    pick(hero, factories.asi_feat(club), pre=True)
    assert numbers.pending_sources(build.load_build(hero)) == []
    assigned(hero)
    assert len(numbers.pending_sources(build.load_build(hero))) == 1
