import pytest

from character_options import effects
from character_options.forms_effects import EffectRowForm

pytestmark = pytest.mark.story("U726")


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


@pytest.mark.story("U821")
@pytest.mark.parametrize("value", [1, 17, 20])
@pytest.mark.parametrize("condition", ["no_armor", "no_armor_no_shield"])
def test_flat_base_valid(value, condition):
    assert _errors(_effect(amount="flat_base", value=value, condition=condition)) == []


@pytest.mark.story("U821")
@pytest.mark.parametrize("value", [-3, 0, 21, 17.5, True])
def test_flat_base_requires_positive_whole_number_in_range(value):
    assert _errors(_effect(amount="flat_base", value=value)) == [
        "Effect 1: A flat base AC is a whole number from 1 to 20."
    ]


@pytest.mark.story("U821")
def test_flat_base_requires_unarmored_ac_target_and_condition():
    assert _errors(_effect(target="ac", amount="flat_base", value=17)) == [
        "Effect 1: A flat base is only for AC without armor."
    ]
    assert _errors(_effect(amount="flat_base", value=17, condition="always")) == [
        "Effect 1: AC without armor needs the condition no armor, no armor and no shield, "
        "or light or no armor and no shield."
    ]


@pytest.mark.story("U821")
def test_flat_base_description_and_form_choice():
    assert (
        effects.describe(_effect(amount="flat_base", value=17))
        == "AC 17 without Dexterity while wearing no armor"
    )
    assert ("flat_base", "Flat base AC (no Dexterity)") in EffectRowForm().fields["amount"].choices
