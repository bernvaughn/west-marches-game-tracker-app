"""Tests for the with_save flag on an ability choice."""

import pytest
from django.core.exceptions import ValidationError

from character_build import build, numbers
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import grant, hero, pick  # noqa: F401
from character_options import effects
from character_options.forms_effects import EffectFormSet, effect_rows

pytestmark = pytest.mark.story("U1513")

RESILIENT = {
    "id": "e1",
    "target": "ability",
    "key": "choice",
    "choose": {"count": 1, "from": [], "same_max": 1},
    "amount": "fixed",
    "value": 1,
    "cap": 20,
    "with_save": True,
}


def errors(effect):
    return effects.effect_errors([effect], source_kind="feat")


def test_the_shape_is_valid_and_described():
    assert errors(RESILIENT) == []
    assert effects.describe(RESILIENT) == "+1 to 1 ability and proficiency in its save, max 20"


def test_normalize_does_not_add_the_field():
    plain = {k: v for k, v in RESILIENT.items() if k != "with_save"}
    assert "with_save" not in effects.normalize([plain])[0]
    assert effects.normalize([RESILIENT])[0]["with_save"] is True


@pytest.mark.parametrize(
    "bad",
    [
        {**RESILIENT, "with_save": False},
        {**RESILIENT, "with_save": "yes"},
        {**RESILIENT, "target": "save"},
        {**RESILIENT, "key": "wisdom", "choose": None},
        {**RESILIENT, "choose": {"count": 2, "from": [], "same_max": 1}},
        {**RESILIENT, "amount": "proficient"},
        {**RESILIENT, "condition": "while_on"},
    ],
)
def test_bad_shapes_are_refused(bad):
    bad = {k: v for k, v in bad.items() if v is not None}
    assert errors(bad)


@pytest.mark.django_db
def test_the_chosen_ability_rises_and_its_save_is_proficient(club, hero):  # noqa: F811
    feat = factories._feat(club, "Resilient", [RESILIENT])
    hero.constitution = 14
    hero.save()
    before = numbers.sheet_number(hero, "ability", "constitution").total
    pick(hero, feat, parts={"e1": ["constitution"]})
    assert numbers.sheet_number(hero, "ability", "constitution").total == before + 1
    assert build.proficiencies(hero).saves == {"constitution": ("Resilient",)}


@pytest.mark.django_db
def test_a_save_from_another_source_is_refused(club, hero):  # noqa: F811
    feat = factories._feat(club, "Resilient", [RESILIENT])
    grant(club, hero, [{"target": "save", "key": "wisdom", "amount": "proficient"}])
    with pytest.raises(ValidationError) as caught:
        numbers.validate_parts(hero, feat, {"e1": ["wisdom"]})
    assert "You already have proficiency in Wisdom saves. Choose another ability." in (
        caught.value.messages
    )
    assert numbers.validate_parts(hero, feat, {"e1": ["constitution"]}) == {"e1": ["constitution"]}


@pytest.mark.django_db
def test_the_form_keeps_the_box(club):
    rows = effect_rows([RESILIENT])
    assert rows[0]["with_save"] is True
    formset = EffectFormSet(effects=[RESILIENT], prefix="effects")
    assert "Also give save proficiency" in str(formset.forms[0]["with_save"].label)
    assert formset.collect(source_kind="feat") == effects.normalize([RESILIENT])
