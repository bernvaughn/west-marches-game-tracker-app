import pytest

from character_build import numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.story("U841")]


def _effect(**kw):
    return {"id": "e1", "target": "ac", "amount": "fixed", "value": 4, "condition": "while_on"} | kw


def test_off_line_is_a_note_and_adds_nothing(club, hero):  # noqa: F811
    base = numbers.sheet_number(hero, "ac").total
    feature = grant(club, hero, [_effect()], state_name="Withdrawn", name="Shell Defense")
    got = numbers.sheet_number(hero, "ac")
    assert got.total == base
    line = got.effects[0]
    assert (line.counted, line.detail) == (False, "While Withdrawn: AC +4")
    assert feature.state_name == "Withdrawn"


def test_on_adds_to_a_hand_base(club, hero):  # noqa: F811
    base = numbers.sheet_number(hero, "ac").total
    feature = grant(club, hero, [_effect()], state_name="Withdrawn")
    got = numbers.numbers_with(hero, on={f"state-{feature.pk}"})[("ac", "")]
    assert got.total == base + 4


def test_save_advantage_shows_only_while_on(club, hero):  # noqa: F811
    adv = {"target": "save", "key": "strength", "amount": "advantage", "value": 0}
    feature = grant(club, hero, [_effect(**adv)], state_name="Withdrawn")
    assert not numbers.sheet_number(hero, "save", "strength").advantage
    on = numbers.numbers_with(hero, on={f"state-{feature.pk}"})
    assert on[("save", "strength")].advantage


def test_condition_holds_reads_the_set_of_states():
    assert numbers.condition_holds("while_on", None) is False
    assert numbers.condition_holds("while_on", None, on={"state-1"}, state_key="state-1") is True
    assert numbers.condition_holds("while_on", None, on={"state-2"}, state_key="state-1") is False
