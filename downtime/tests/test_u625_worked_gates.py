"""Adventure ability gates read the worked ability scores."""

import pytest

from character_build import numbers
from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, OptionFeature
from core import request_memo
from downtime.adventure.gates import HIDDEN, OPEN, gate_state

pytestmark = [pytest.mark.django_db, pytest.mark.story("U625")]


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
    character.level = 3
    character.strength = 10
    character.save()
    character.slot_feature = slot
    return character


def strength_feat(club):
    return factories._feat(
        club,
        "Strong",
        [{"target": "ability", "key": "strength", "amount": "fixed", "value": 2}],
    )


def pick(hero, feat, *, pre=False):
    return CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat=feat, pre_automation=pre
    )


def choice(make_adventure, action, minimum=12):
    root = make_adventure(
        action,
        {
            "text": "A choice",
            "choices": [
                {
                    "label": "Enter",
                    "gate": {"ability": "strength", "min": minimum},
                    "goes_to": {"outcome": {}},
                }
            ],
        },
    )
    return root.choices.get()


def test_a_feat_picked_after_the_switch_opens_the_gate(club, hero, action, make_adventure):
    gate = choice(make_adventure, action)
    assert gate_state(hero, gate).state == HIDDEN
    pick(hero, strength_feat(club))
    assert gate_state(hero, gate).state == OPEN


def test_a_feat_from_before_the_switch_does_not_count(club, hero, action, make_adventure):
    gate = choice(make_adventure, action)
    pick(hero, strength_feat(club), pre=True)
    assert gate_state(hero, gate).state == HIDDEN


@pytest.mark.parametrize(("score", "state"), [(12, OPEN), (11, HIDDEN)])
def test_a_hand_entered_score_is_compared(hero, action, make_adventure, score, state):
    hero.strength = score
    assert gate_state(hero, choice(make_adventure, action)).state == state


def test_a_blank_score_hides_the_gate(club, hero, action, make_adventure):
    hero.strength = None
    hero.save()
    pick(hero, strength_feat(club))
    assert gate_state(hero, choice(make_adventure, action)).state == HIDDEN


def test_many_gates_in_one_request_work_the_scores_once(
    monkeypatch, club, hero, action, make_adventure
):
    root = make_adventure(
        action,
        {
            "text": "Choices",
            "choices": [
                {
                    "label": f"Door {minimum}",
                    "gate": {"ability": "strength", "min": minimum},
                    "goes_to": {"outcome": {}},
                }
                for minimum in (8, 10, 12)
            ],
        },
    )
    gates = list(root.choices.order_by("gate_min"))
    calls = []
    real = numbers._compute
    monkeypatch.setattr(numbers, "_compute", lambda state: calls.append(1) or real(state))
    token = request_memo._store.set({})
    try:
        states = [gate_state(hero, gate).state for gate in gates]
    finally:
        request_memo._store.reset(token)
    assert states == [OPEN, OPEN, HIDDEN]
    assert len(calls) == 1
