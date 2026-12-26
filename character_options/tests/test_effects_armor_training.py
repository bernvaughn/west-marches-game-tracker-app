from pathlib import Path

import pytest

from character_options import effects

pytestmark = pytest.mark.story("U1661")

TRAIN = {"id": "t", "target": "armor_training", "key": "medium", "amount": "proficient"}


def errors(effect):
    return effects.effect_errors([effect], source_kind="feat")


@pytest.mark.parametrize("key", ["light", "medium", "heavy", "shield"])
def test_each_key_is_accepted(key):
    assert errors({**TRAIN, "key": key}) == []


@pytest.mark.parametrize("amount", ["fixed", "expertise", "advantage"])
def test_other_amounts_are_refused(amount):
    assert errors({**TRAIN, "amount": amount, "value": 1})


def test_blank_unknown_key_choice_and_condition_are_refused():
    assert errors({**TRAIN, "key": ""})
    assert errors({**TRAIN, "key": "bogus"})
    assert errors({**TRAIN, "key": "choice", "choose": {"count": 1, "from": [], "same_max": 1}})
    assert errors({**TRAIN, "condition": "armor"})


def test_describe():
    assert effects.describe(TRAIN) == "Training with Medium armor"


def test_proficient_error_text():
    got = errors({"id": "s", "target": "speed", "amount": "proficient", "value": 0})
    assert any("weapon training or armor training." in e for e in got)


def test_connector_describes_the_target():
    from agent_access.mcp import tools_describe

    assert "armor_training" in Path(tools_describe.__file__).read_text()
