import pytest

from character_options import effects

pytestmark = pytest.mark.story("U837")

ATTACK = {"id": "a", "target": "attack", "key": "ranged", "amount": "fixed", "value": 2}
TRAIN = {"id": "t", "target": "weapon_training", "key": "martial", "amount": "proficient"}


def errors(effect):
    return effects.effect_errors([effect], source_kind="feat")


def test_valid_effects():
    assert errors(ATTACK) == []
    assert errors(TRAIN) == []
    assert errors({**TRAIN, "key": "hand_crossbow"}) == []


@pytest.mark.parametrize("base", [ATTACK, TRAIN])
def test_refuse_blank_key_unknown_key_choice_and_condition(base):
    assert errors({**base, "key": ""})
    assert errors({**base, "key": "bogus"})
    assert errors({**base, "key": "choice", "choose": {"count": 1, "from": [], "same_max": 1}})
    assert errors({**base, "condition": "armor"})


def test_refuse_wrong_amount():
    assert errors({**ATTACK, "amount": "proficiency", "value": 0})
    assert errors({**ATTACK, "amount": "proficient", "value": 0})
    assert errors({**TRAIN, "amount": "fixed", "value": 1})
    assert errors({**TRAIN, "amount": "expertise", "value": 0})


def test_describe():
    assert effects.describe(ATTACK) == "+2 to Ranged weapon attacks"
    assert effects.describe(TRAIN) == "Proficiency with Martial weapons"
    assert effects.describe({**TRAIN, "key": "hand_crossbow"}) == "Proficiency with Hand Crossbow"
