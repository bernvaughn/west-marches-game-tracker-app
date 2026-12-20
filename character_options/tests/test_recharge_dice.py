"""A feature use can come back after a number of long rests (A117, U845)."""

from types import SimpleNamespace

import pytest

from character_options import feature_numbers as fn
from character_options import rules
from character_options.forms_features import FeatureForm
from character_options.models import OptionFeature, Species
from character_options.tests.test_feature_numbers_form import post_data, url

pytestmark = [pytest.mark.story("A117")]

BASE = {"name": "Lethargy Resilience", "level": 1, "uses_kind": "fixed", "uses_count": 1}


def errors(**extra):
    return rules.feature_field_errors({**BASE, **extra})


def test_long_dice_is_a_known_recharge():
    assert "long_dice" in rules.RECHARGE_KEYS
    assert "recharge" not in errors(recharge="long_dice", recharge_dice="1d4")


@pytest.mark.parametrize(
    ("dice", "text"),
    [
        ("", "Type the dice, such as 1d4."),
        ("   ", "Type the dice, such as 1d4."),
        ("x", None),
        ("1d4+100000000", "at most 12"),
    ],
)
def test_long_dice_needs_good_dice(dice, text):
    message = errors(recharge="long_dice", recharge_dice=dice).get("recharge_dice")
    assert message
    if text:
        assert text in message


def test_dice_with_another_recharge_are_refused():
    message = errors(recharge="long", recharge_dice="1d4")["recharge_dice"]
    assert message == "Dice are only for recharge after a number of long rests."
    assert "recharge_dice" not in errors(recharge="long", recharge_dice="")


def test_key_is_optional():
    assert "recharge_dice" not in errors(recharge="long_dice")


def test_normalize():
    assert rules.normalize_recharge_dice(" 1D4 ") == "1d4"
    assert rules.normalize_recharge_dice(" nope ") == "nope"
    assert rules.normalize_recharge_dice(None) == ""


@pytest.fixture
def species(club):
    return Species.objects.create(club=club, name="Khoravar")


@pytest.mark.django_db
def test_form_create_and_edit(club, species):
    data = {
        "name": "Lethargy Resilience",
        "level": "1",
        "description": "x",
        "uses_kind": "fixed",
        "uses_count": "1",
        "recharge": "long_dice",
        "recharge_dice": " 1D4 ",
    }
    form = FeatureForm(data, club=club, source=species)
    assert form.is_valid(), form.errors
    feature = form.save()
    feature.refresh_from_db()
    assert (feature.recharge, feature.recharge_dice) == ("long_dice", "1d4")
    assert fn.uses_summary(feature) == "1 use, after 1d4 long rests"
    assert (
        FeatureForm(club=club, source=species, instance=feature).initial["recharge_dice"] == "1d4"
    )

    edit = FeatureForm(
        {**data, "recharge_dice": "1d6"}, club=club, source=species, instance=feature
    )
    assert edit.is_valid(), edit.errors
    edit.save()
    feature.refresh_from_db()
    assert feature.recharge_dice == "1d6"


@pytest.mark.django_db
def test_form_refuses_blank_and_stray_dice(club, species):
    base = {"name": "A", "level": "1", "description": "x", "uses_kind": "fixed", "uses_count": "1"}
    blank = FeatureForm({**base, "recharge": "long_dice"}, club=club, source=species)
    assert not blank.is_valid()
    assert "recharge_dice" in blank.errors
    stray = FeatureForm(
        {**base, "recharge": "long", "recharge_dice": "1d4"}, club=club, source=species
    )
    assert not stray.is_valid()
    assert "recharge_dice" in stray.errors


def test_uses_summary_without_dice_attribute():
    feature = SimpleNamespace(uses_kind="fixed", uses_count=1, recharge="long_dice")
    assert fn.uses_summary(feature) == "1 use, after a number of long rests"


@pytest.mark.django_db
def test_admin_form_and_list_and_reactivation(club, club_admin, login, species):
    c = login(club_admin)
    create = url("create", club, "species", species)
    page = c.get(create)
    assert 'name="recharge_dice"' in page.content.decode()
    response = c.post(
        create,
        post_data(
            name="Lethargy Resilience",
            uses_kind="fixed",
            uses_count="1",
            recharge="long_dice",
            recharge_dice="1d4",
        ),
    )
    assert response.status_code == 302
    feature = OptionFeature.objects.get(name="Lethargy Resilience")
    assert feature.recharge_dice == "1d4"
    listing = c.get(url("list", club, "species", species))
    assert "1 use, after 1d4 long rests" in listing.content.decode()

    feature.is_active = False
    feature.save()
    back = c.post(url("restore", club, "species", species, feature.pk))
    assert back.status_code == 302
    feature.refresh_from_db()
    assert feature.is_active
