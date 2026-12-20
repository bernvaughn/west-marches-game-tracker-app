"""Damage resistance grants on features and feature options."""

from types import SimpleNamespace

import pytest

from agent_access.mcp.tools_describe import describe_mcp
from character_options import effects
from character_options.models import CharacterClass, FeatureOption, OptionFeature
from character_options.tests.test_effects_admin import HX, feature_url, rows

RESISTANCE = {"target": "resistance", "key": "fire", "amount": "resistance"}


@pytest.mark.django_db
@pytest.mark.story("U817")
def test_option_resistance_round_trip(club, club_admin, login):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club, name="Elemental Ward", character_class=fighter, choice_kind="option"
    )
    option = FeatureOption.objects.create(feature=feature, name="Fire Ward")
    client = login(club_admin)
    url = feature_url("option_edit", club, fighter, feature.pk, option.pk)
    edit_page = feature_url("edit", club, fighter, feature.pk)
    prefix = f"opt{option.pk}"

    page = client.get(edit_page)
    assert page.status_code == 200
    html = page.content.decode()
    assert '<option value="resistance">Damage resistance</option>' in html
    assert '<optgroup label="Damage type">' in html
    assert '<option value="fire">Fire</option>' in html

    data = {"name": option.name, **rows(RESISTANCE, prefix=prefix)}
    assert client.post(url, data, **HX).status_code == 200
    option.refresh_from_db()
    saved = option.effects
    assert saved == effects.normalize([RESISTANCE])

    html = client.get(edit_page).content.decode()
    assert '<option value="resistance" selected>Damage resistance</option>' in html
    assert '<option value="resistance" selected>Resistance</option>' in html
    assert '<option value="fire" selected>Fire</option>' in html
    data = {
        "name": option.name,
        **rows(RESISTANCE | {"id": saved[0]["id"]}, prefix=prefix, initial=1),
    }
    assert client.post(url, data, **HX).status_code == 200
    option.refresh_from_db()
    assert option.effects == saved


@pytest.mark.story("U817")
@pytest.mark.parametrize("source_kind", ["feature", "option"])
def test_resistance_validation(source_kind):
    assert effects.effect_errors(effects.normalize([RESISTANCE]), source_kind=source_kind) == []


@pytest.mark.story("U817")
@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"amount": "fixed", "value": 1}, "Damage resistance takes the resistance amount."),
        ({"target": "ac", "key": ""}, "Resistance is only for damage resistance."),
        ({"value": 1}, "This amount has no value."),
        ({"condition": "armor"}, "Damage resistance always applies."),
        ({"key": "unknown"}, "Unknown damage resistance key."),
    ],
)
def test_invalid_resistance(changes, message):
    rows = effects.normalize([RESISTANCE | changes])
    assert effects.effect_errors(rows, source_kind="feature") == [f"Effect 1: {message}"]


@pytest.mark.story("U817")
def test_describe_resistance():
    assert effects.describe(RESISTANCE) == "Resistance to Fire damage"
    choice = RESISTANCE | {"key": "choice", "choose": {"count": 1, "from": ["fire", "cold"]}}
    assert effects.effect_errors(effects.normalize([choice]), source_kind="option") == []
    assert effects.describe(choice) == "Resistance to 1 damage type from Fire, Cold"


@pytest.mark.django_db
@pytest.mark.story("U817")
def test_describe_mcp_resistance(club):
    rule = describe_mcp(SimpleNamespace(club=club), topic="character_build")["effects_rule"]
    assert "target resistance" in rule
    assert '{"target":"resistance","key":"fire","amount":"resistance"}' in rule
