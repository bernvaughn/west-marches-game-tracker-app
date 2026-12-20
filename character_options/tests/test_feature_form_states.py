"""The feature form sets the state name and choice timing (A116)."""

import pytest

from character_options.forms_features import FeatureForm, FeatureOptionForm
from character_options.models import FeatureOption, OptionFeature, Species
from character_options.tests.test_effects_admin import rows

pytestmark = [pytest.mark.django_db, pytest.mark.story("A116")]

WHILE_ON = {"target": "ac", "value": "1", "condition": "while_on"}


@pytest.fixture
def species(club):
    return Species.objects.create(club=club, name="Shifter")


def _post(club, species, instance=None, **extra):
    data = {"name": "Shifting", "level": "1", "description": "x", **extra}
    form = FeatureForm(data, club=club, source=species, instance=instance)
    return form


def test_form_has_both_fields(club, species):
    form = FeatureForm(club=club, source=species)
    assert "state_name" in form.fields
    assert "choice_timing" in form.fields


def test_set_and_clear_state_name_and_timing(club, species):
    form = _post(
        club,
        species,
        state_name=" Shifted ",
        choice_kind="option",
        choice_count="1",
        choice_timing="use",
    )
    assert form.is_valid(), form.errors
    feature = form.save()
    feature.refresh_from_db()
    assert (feature.state_name, feature.choice_timing) == ("Shifted", "use")
    initial = FeatureForm(club=club, source=species, instance=feature).initial
    assert (initial["state_name"], initial["choice_timing"]) == ("Shifted", "use")

    cleared = _post(club, species, instance=feature, state_name="", choice_kind="option")
    cleared.data["choice_count"] = "1"
    assert cleared.is_valid(), cleared.errors
    cleared.save()
    feature.refresh_from_db()
    assert (feature.state_name, feature.choice_timing) == ("", "build")


def test_timing_on_a_kind_that_is_not_timed_is_refused(club, species):
    form = _post(club, species, choice_kind="feat", choice_count="1", choice_timing="use")
    assert not form.is_valid()
    assert "choice_timing" in form.errors


def test_long_state_name_is_refused(club, species):
    assert "state_name" in _post(club, species, state_name="x" * 31).errors


def test_clearing_state_name_is_refused_while_an_option_uses_while_on(club, species):
    feature = OptionFeature.objects.create(
        club=club,
        species=species,
        name="Shifting",
        state_name="Shifted",
        choice_kind="option",
        choice_count=1,
    )
    option = FeatureOption.objects.create(
        feature=feature,
        name="Wings",
        effects=[
            {"id": "e1", "target": "ac", "amount": "fixed", "value": 1, "condition": "while_on"}
        ],
    )
    assert option.pk
    form = _post(club, species, instance=feature, state_name="", choice_kind="option")
    form.data["choice_count"] = "1"
    assert not form.is_valid()


def _option_form(feature, option, **row):
    data = {
        "name": "Wings",
        "description": "",
        **rows({**WHILE_ON, **row}, prefix=f"opt{option.pk}"),
    }
    return FeatureOptionForm(data, instance=option, feature=feature)


@pytest.mark.parametrize("state_name,valid", [("Shifted", True), ("", False)])
def test_option_form_checks_while_on_against_the_feature(club, species, state_name, valid):
    feature = OptionFeature.objects.create(
        club=club,
        species=species,
        name="Shifting",
        state_name=state_name,
        choice_kind="option",
        choice_count=1,
    )
    option = FeatureOption.objects.create(feature=feature, name="Wings")
    assert _option_form(feature, option).is_valid() is valid
