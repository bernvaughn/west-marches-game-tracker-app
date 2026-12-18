"""Tests for the ability score method rules."""

import pytest
from django.core.exceptions import ValidationError

from character_build import ability_methods as methods
from character_build.models import ClubAbilityRules
from character_build.tests.ability_factories import KEYS, rolled
from player_characters.models import Character

pytestmark = pytest.mark.story("U718")


def scores(*values):
    return dict(zip(KEYS, values, strict=True))


def rules(budget=27):
    return ClubAbilityRules(point_buy_budget=budget)


def messages(method, values, **kw):
    with pytest.raises(ValidationError) as caught:
        methods.validate(method, values, rules=kw.pop("rules", rules()), **kw)
    return caught.value.messages


def test_methods_match_the_model_choices():
    assert methods.METHODS == tuple(v for v, _ in Character.AbilityMethod.choices)


def test_point_cost_and_budget():
    exact = scores(15, 15, 15, 8, 8, 8)
    assert methods.point_cost(exact) == 27
    assert methods.validate("point_buy", exact, rules=rules()) == exact
    assert messages("point_buy", scores(15, 15, 15, 9, 8, 8)) == ["You spent 28 of 27 points."]
    assert methods.validate("point_buy", scores(8, 8, 8, 8, 8, 8), rules=rules(0))
    assert messages("point_buy", scores(9, 8, 8, 8, 8, 8), rules=rules(0))
    assert messages("point_buy", scores(16, 8, 8, 8, 8, 8))


def test_array_uses_each_number_once():
    ok = scores(8, 10, 12, 13, 14, 15)
    assert methods.validate("array", ok, rules=rules()) == ok
    assert messages("array", scores(15, 15, 13, 12, 10, 8))


def test_free_entry_range():
    assert methods.validate("free", scores(1, 30, 10, 10, 10, 10), rules=rules())
    assert messages("free", scores(0, 10, 10, 10, 10, 10))
    assert messages("free", scores(10, 31, 10, 10, 10, 10))


def test_roll_must_be_a_permutation_of_the_totals(character):
    roll = rolled(character)
    assert methods.validate("roll", scores(8, 10, 11, 12, 14, 15), rules=rules(), roll=roll)
    assert messages("roll", scores(15, 15, 11, 12, 14, 8), roll=roll)
    assert messages("roll", scores(8, 10, 11, 12, 14, 15)) == ["Roll your scores first."]


def test_every_message_arrives_together():
    got = messages("free", {"strength": "x", "dexterity": 10, "bogus": 5})
    assert any("whole number" in m for m in got)
    assert any("Unknown ability" in m for m in got)
    assert any("Give a score for Constitution" in m for m in got)
    assert messages("magic", scores(8, 8, 8, 8, 8, 8)) == ["Choose an ability score method."]
    assert methods.validate(
        "free", {k: str(v) for k, v in scores(9, 9, 9, 9, 9, 9).items()}, rules=rules()
    )
