"""Tests for the speed effect target."""

import pytest

from character_options import effects

STORY = "U1374"
pytestmark = pytest.mark.story(STORY)


def errors(**kw):
    item = {"id": "s1", "target": "speed", "amount": "fixed", "value": 30, **kw}
    return effects.effect_errors([item], source_kind="feat")


def test_a_fixed_speed_is_valid():
    assert errors() == []
    assert errors(value=-120) == [] and errors(value=120) == []


@pytest.mark.parametrize(
    "kw",
    [
        {"key": "walk"},
        {"amount": "per_level"},
        {"value": 0},
        {"value": 121},
        {"condition": "while_on"},
    ],
)
def test_other_speed_effects_are_refused(kw):
    assert errors(**kw)


def feature_errors(**kw):
    item = {"id": "s1", "target": "speed", "amount": "level_table", "value": 0, **kw}
    return effects.effect_errors([item], source_kind="feature")


def test_level_table_and_no_heavy_armor_are_valid_on_a_feature():
    assert feature_errors() == []
    assert feature_errors(amount="fixed", value=10, condition="no_heavy_armor") == []


@pytest.mark.parametrize("kind", ["feat", "option"])
def test_level_table_is_refused_off_a_feature(kind):
    item = {"id": "s1", "target": "speed", "amount": "level_table", "value": 0}
    assert effects.effect_errors([item], source_kind=kind)


def test_level_table_is_refused_on_other_targets_and_with_a_value():
    assert feature_errors(target="initiative")
    assert feature_errors(value=5)


def test_plain_words_for_the_new_condition_and_amount():
    text = effects.describe(
        {"target": "speed", "amount": "level_table", "condition": "no_heavy_armor"}
    )
    assert "level table" in text and "while wearing no heavy armor" in text
