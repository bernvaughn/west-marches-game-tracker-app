"""Tests for the temp HP effect target and the proficiency_times amount."""

import pytest

from character_options import effects

STORY = "U850"


def one(**kw):
    base = {"id": "t1", "target": "temp_hp", "amount": "proficiency_times", "value": 2}
    return effects.normalize([{**base, **kw}])


def errors(items, source_kind="feature"):
    return effects.effect_errors(items, source_kind=source_kind)


@pytest.mark.story(STORY)
def test_valid_temp_hp_effects():
    assert errors(one()) == []
    assert errors(one(amount="fixed", value=5)) == []


@pytest.mark.story(STORY)
@pytest.mark.parametrize("value", [0, 6, -1])
def test_proficiency_times_out_of_range(value):
    assert errors(one(value=value))


@pytest.mark.story(STORY)
def test_fixed_temp_hp_out_of_range():
    assert errors(one(amount="fixed", value=21))
    assert errors(one(amount="fixed", value=0))


@pytest.mark.story(STORY)
def test_proficiency_times_is_for_temp_hp_only():
    assert errors(one(target="max_hp"), source_kind="feat")


@pytest.mark.story(STORY)
def test_temp_hp_other_rules():
    assert errors(one(amount="proficiency"))
    assert errors(one(condition="no_armor"))
    assert errors(one(), source_kind="feat")
    assert errors(one(), source_kind="option")


@pytest.mark.story(STORY)
def test_describe_text():
    text = effects.describe(one()[0])
    assert text == "Temp HP 2 x proficiency bonus"
