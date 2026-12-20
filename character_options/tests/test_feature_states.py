import pytest

from character_build import numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options import effects, rules
from character_options.models import FeatureOption, OptionFeature, Species

ADMIN = pytest.mark.story("A116")


def _while_on(**kw):
    return {"id": "e1", "target": "ac", "amount": "fixed", "value": 1, "condition": "while_on"} | kw


def _errors(effect, state_name=""):
    return effects.effect_errors(
        effects.normalize([effect]), source_kind="feature", state_name=state_name
    )


def _feature(club, **kw):
    species = Species.objects.create(club=club, name="Shifter")
    return OptionFeature.objects.create(club=club, species=species, name="Shifting", level=1, **kw)


@ADMIN
@pytest.mark.django_db
def test_feature_saves_state_name_and_timing(club):
    feature = _feature(club, state_name="Shifted", choice_timing="use")
    feature.refresh_from_db()
    assert (feature.state_name, feature.choice_timing) == ("Shifted", "use")
    other = OptionFeature.objects.create(club=club, species=feature.species, name="Plain", level=1)
    assert (other.state_name, other.choice_timing) == ("", "build")


@ADMIN
def test_while_on_needs_a_state_name():
    assert _errors(_while_on()) == ["Effect 1: While on needs a feature with a state name."]
    assert _errors(_while_on(), "Shifted") == []


@ADMIN
@pytest.mark.parametrize(
    "kw",
    [
        {"target": "speed"},
        {"target": "skill", "key": "stealth", "amount": "proficient", "value": 0},
        {"target": "skill", "key": "stealth", "amount": "expertise", "value": 0},
    ],
)
def test_while_on_refused_for_other_targets_and_amounts(kw):
    assert _errors(_while_on(**kw), "Shifted")


@ADMIN
def test_save_advantage_only_while_on():
    adv = {"target": "save", "key": "strength", "amount": "advantage", "value": 0}
    assert _errors(_while_on(**adv), "Shell") == []
    assert _errors(_while_on(**adv, condition="always"), "Shell")


@ADMIN
@pytest.mark.django_db
def test_option_effect_checks_its_feature_state_name(club):
    from django.core.exceptions import ValidationError

    feature = _feature(club, choice_kind="option", choice_count=1)
    option = FeatureOption(feature=feature, name="Wings", effects=[_while_on()])
    with pytest.raises(ValidationError):
        option.clean()
    feature.state_name = "Shifted"
    option.clean()


@ADMIN
@pytest.mark.django_db
def test_state_name_cannot_go_while_an_option_uses_it(club):
    from django.core.exceptions import ValidationError

    feature = _feature(club, choice_kind="option", choice_count=1, state_name="Shifted")
    FeatureOption.objects.create(feature=feature, name="Wings", effects=[_while_on()])
    feature.state_name = ""
    with pytest.raises(ValidationError) as caught:
        feature.clean()
    assert "state_name" in caught.value.message_dict


@ADMIN
@pytest.mark.parametrize(
    ("fields", "ok"),
    [
        ({"choice_kind": "option", "choice_count": 1, "choice_timing": "use"}, True),
        ({"choice_kind": "skill", "choice_count": 1, "choice_timing": "long_rest"}, True),
        ({"choice_kind": "feat", "choice_count": 1, "choice_timing": "use"}, False),
        ({"choice_kind": "subclass", "choice_count": 1, "choice_timing": "use"}, False),
        ({"choice_kind": "option", "choice_count": 2, "choice_timing": "use"}, False),
        ({"choice_kind": "", "choice_count": 0, "choice_timing": "use"}, False),
        ({"choice_kind": "option", "choice_count": 1, "choice_timing": "daily"}, False),
        ({"choice_kind": "", "choice_count": 0, "choice_timing": "build"}, True),
    ],
)
def test_choice_timing_rules(fields, ok):
    base = {"name": "F", "level": 1}
    errors = rules.feature_field_errors(base | fields)
    assert ("choice_timing" not in errors) is ok


@ADMIN
def test_state_name_length():
    long = "x" * (rules.STATE_NAME_MAX + 1)
    assert "state_name" in rules.feature_field_errors({"name": "F", "level": 1, "state_name": long})


@pytest.mark.story("U840")
@pytest.mark.django_db
def test_sheet_ignores_a_while_on_effect(club, hero):  # noqa: F811
    before = {k: v.total for k, v in numbers.sheet_numbers(hero).items()}
    grant(club, hero, [_while_on()], state_name="Shifted")
    after = numbers.sheet_numbers(hero)
    assert {k: v.total for k, v in after.items()} == before
    assert numbers.condition_holds("while_on", None) is False
