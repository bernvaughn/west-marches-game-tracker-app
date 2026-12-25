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
