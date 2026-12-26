"""Tests for the effect hint in the inline editor of a feature option."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, FeatureOption, OptionFeature
from character_options.tests.test_effects_admin import rows

HX = {"HTTP_HX_REQUEST": "true"}
TEXT = "Your base AC is 10 + your Dexterity modifier + your Charisma modifier."


@pytest.fixture
def option(club):
    source = CharacterClass.objects.create(club=club, name="Bard")
    feature = OptionFeature.objects.create(
        club=club, character_class=source, name="Style", level=1, choice_kind="option"
    )
    opt = FeatureOption.objects.create(feature=feature, name="Dancer", description=TEXT)
    url = reverse(
        "character_options:feature_option_edit",
        args=[club.slug, "classes", source.pk, feature.pk, opt.pk],
    )
    return opt, url


def post(opt, **extra):
    data = {"name": "Dancer", "description": TEXT}
    data.update(rows(prefix=f"opt{opt.pk}"))
    data.update(extra)
    return data


@pytest.mark.django_db
@pytest.mark.story("U1755")
def test_option_without_effect_shows_hint(club, club_admin, login, option):
    opt, url = option
    r = login(club_admin).post(url, post(opt, effect_hint_apply="zzz"), **HX)
    assert r.status_code == 200
    assert 'data-effect-hint="ac_base"' in r.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1756")
def test_apply_fills_a_row_and_keeps_edits(club, club_admin, login, option):
    opt, url = option
    r = login(club_admin).post(url, post(opt, name="Dancer 2", effect_hint_apply="ac_base"), **HX)
    html = r.content.decode()
    assert 'value="Dancer 2"' in html
    assert f'name="opt{opt.pk}-0-target"' in html
    assert '<option value="ac_base" selected>' in html
    assert "Add this effect" not in html
    opt.refresh_from_db()
    assert opt.effects == [] and opt.name == "Dancer"


@pytest.mark.django_db
@pytest.mark.story("U1757")
def test_dismiss_is_saved_for_the_option(club, club_admin, login, option):
    opt, url = option
    login(club_admin).post(url, post(opt, effect_hint_dismiss="ac_base"), **HX)
    opt.refresh_from_db()
    assert opt.effect_hints_dismissed == ["ac_base"]
    assert opt.description == TEXT
    page = login(club_admin).post(url, post(opt, effect_hint_apply="zzz"), **HX)
    assert "data-effect-hint" not in page.content.decode()
