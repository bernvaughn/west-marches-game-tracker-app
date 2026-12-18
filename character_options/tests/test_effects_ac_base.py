import pytest

from character_options import effects

pytestmark = pytest.mark.story("U721")


def _effect(**kw):
    base = {"id": "e1", "target": "ac_base", "amount": "fixed", "value": 3}
    base["condition"] = "no_armor"
    return base | kw


def _errors(effect):
    return effects.effect_errors(effects.normalize([effect]), source_kind="feat")


def test_valid_effects():
    assert _errors(_effect()) == []
    assert _errors(_effect(amount="ability_mod", value=0, ability="constitution")) == []
    assert _errors(_effect(condition="no_armor_no_shield")) == []


@pytest.mark.parametrize(
    "kw",
    [
        {"key": "dexterity"},
        {"key": "choice", "choose": {"count": 1}},
        {"cap": 20},
        {"amount": "per_level"},
        {"amount": "proficiency", "value": 0},
        {"condition": "always"},
        {"condition": "armor"},
    ],
)
def test_refused_effects(kw):
    assert _errors(_effect(**kw))


def test_describe():
    assert (
        effects.describe(_effect(amount="ability_mod", value=0, ability="constitution"))
        == "AC 10 + Dexterity + Constitution modifier while wearing no armor"
    )
    assert effects.describe(_effect()) == "AC 10 + Dexterity + 3 while wearing no armor"
    assert effects.describe(_effect(value=-1)) == "AC 10 + Dexterity − 1 while wearing no armor"
