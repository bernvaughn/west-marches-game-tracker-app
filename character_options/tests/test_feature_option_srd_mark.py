"""SRD feature options keep their origin and club edits across seed runs."""

import pytest

from character_options.models import FeatureOption
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_effects_admin import HX, feature_url, rows

pytestmark = pytest.mark.django_db


@pytest.fixture
def defense(club):
    seed_default_options(club)
    seed_srd_features(club)
    return FeatureOption.objects.get(
        feature__club=club,
        feature__character_class__name="Fighter",
        feature__edition="2014",
        name="Defense",
    )


@pytest.mark.story("U2377")
def test_mark_existing_options_once(club, defense):
    assert defense.is_srd and not defense.srd_edited
    feature = defense.feature
    feature.options.update(is_srd=False)
    custom = feature.options.create(name="Club style")
    defense.name = "DEFENSE"
    defense.save(update_fields=["name"])
    assert seed_srd_features(club, apply=False).marked_options == feature.options.count() - 1
    assert not feature.options.filter(is_srd=True).exists()
    report = seed_srd_features(club)
    assert report.marked_options == feature.options.count() - 1
    assert list(feature.options.filter(is_srd=False)) == [custom]
    assert seed_srd_features(club).marked_options == 0
    feature.is_srd = False
    feature.save()
    feature.options.update(is_srd=False)
    assert seed_srd_features(club).marked_options == 0


@pytest.mark.story("U2377")
def test_clear_effects_in_editor_and_reseed(club, defense, login, club_admin):
    client = login(club_admin)
    feature = defense.feature
    fighter = feature.character_class
    page = feature_url("edit", club, fighter, feature.pk)
    edit = feature_url("option_edit", club, fighter, feature.pk, defense.pk)
    assert ">SRD</span>" in client.get(page).content.decode()
    assert defense.effects
    data = {"name": defense.name, "description": defense.description}
    assert client.post(edit, data, **HX).status_code == 200
    defense.refresh_from_db()
    assert not defense.srd_edited
    data.update(rows({"DELETE": "on"}, prefix=f"opt{defense.pk}", initial=1))
    assert client.post(edit, data, **HX).status_code == 200
    defense.refresh_from_db()
    assert defense.srd_edited and not defense.effects
    assert ">SRD, edited</span>" in client.get(page).content.decode()
    report = seed_srd_features(club)
    assert any(line.endswith(" / Defense") for line in report.kept_edited)
    defense.refresh_from_db()
    assert not defense.effects


@pytest.mark.story("U2377")
@pytest.mark.parametrize("field", ["name", "description"])
def test_edit_option_text(club, defense, field, login, club_admin):
    feature = defense.feature
    edit = feature_url("option_edit", club, feature.character_class, feature.pk, defense.pk)
    data = {"name": defense.name, "description": defense.description, field: "Club version"}
    assert login(club_admin).post(edit, data, **HX).status_code == 200
    defense.refresh_from_db()
    assert defense.is_srd and defense.srd_edited
