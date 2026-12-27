import pytest

from character_options import effects
from character_options.effect_hints import find_hints
from character_options.forms_effects import EffectFormSet
from character_options.srd import iter_srd_modules
from character_options.tests.test_srd_permanent_rules import _rows, _srd

pytestmark = pytest.mark.story("U1773")

HALF = {"target": "skill", "key": "all", "amount": "half_proficiency"}


@pytest.mark.parametrize("kind", ["feature", "option", "feat"])
def test_editor_accepts_half_proficiency(kind):
    data = {"e-TOTAL_FORMS": "1", "e-INITIAL_FORMS": "0"}
    data.update({f"e-0-{key}": value for key, value in HALF.items()})
    formset = EffectFormSet(data, effects=[], prefix="e")
    assert formset.collect(source_kind=kind) == effects.normalize([HALF])
    assert (
        effects.describe(HALF) == "Half your Proficiency Bonus on skills you are not proficient in"
    )


@pytest.mark.parametrize(
    "change",
    [
        {"key": "arcana"},
        {"target": "initiative", "key": ""},
        {"target": "save", "key": "wisdom"},
        {"condition": "while_on"},
        {"value": 1},
    ],
)
def test_half_proficiency_requires_all_skills_and_no_value(change):
    assert effects.effect_errors(
        effects.normalize([{**HALF, **change}]), source_kind="feat", state_name="Active"
    )


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_bard_hint_recognizes_only_the_matching_amount(edition):
    bard = _srd("Jack of All Trades", edition)
    assert list(bard.effects) == [HALF]
    existing = [{**HALF, "amount": "proficient"}]
    hints = find_hints(bard.description, existing, source_kind="feature")
    assert [hint.effect for hint in hints] == effects.normalize([HALF])
    assert not find_hints(bard.description, bard.effects, source_kind="feature")


def test_no_half_proficiency_hint_for_rounding_up():
    text = next(
        description
        for module in iter_srd_modules()
        for edition, name, description, _ in _rows(module)
        if edition == "2014" and name == "Remarkable Athlete"
    )
    assert not find_hints(text, [], source_kind="feature")


def test_editor_stops_suggesting_the_effect_after_add():
    formset = EffectFormSet(effects=[], prefix="e")
    formset.set_hints(
        _srd("Jack of All Trades", "2024").description,
        source_kind="feature",
        dismissed=[],
        can_dismiss=True,
    )
    hint = formset.hint("half_proficiency")
    assert hint is not None
    assert not formset.as_unbound(preset=hint).hints
