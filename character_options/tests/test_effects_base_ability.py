import pytest

from character_options import effects

pytestmark = [pytest.mark.story("U1640"), pytest.mark.story("U1644")]


def _effect(**kw):
    base = {
        "target": "ac_base",
        "amount": "base_ability",
        "value": 12,
        "ability": "constitution",
        "condition": "light_or_no_armor_no_shield",
    }
    return base | kw


def _errors(effect):
    return effects.effect_errors(effects.normalize([effect]), source_kind="feature")


def test_valid():
    assert _errors(_effect()) == []


@pytest.mark.parametrize(
    "kw",
    [{"target": "ac_bonus"}, {"ability": ""}, {"value": 0}, {"value": effects.VALUE_MAX + 1}],
)
def test_refused(kw):
    assert _errors(_effect(**kw))


def test_describe():
    text = effects.describe(effects.normalize([_effect()])[0])
    assert "12" in text and "Constitution" in text
