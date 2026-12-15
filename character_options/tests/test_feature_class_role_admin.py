"""Tests for the class role on the feature admin pages (U354)."""

# ruff: noqa: F401, F811

import pytest

from character_options.models import OptionFeature
from character_options.tests.test_feature_admin import (
    fighter,
    make,
    post_data,
    sources,
    url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U354")]

HELP = "First class only: for example saving throws."


def test_class_feature_saves_role_and_edit_shows_it(club, club_admin, login, sources):
    source, field = sources["classes"]
    c = login(club_admin)
    r = c.post(url("create", club, "classes", source), post_data(class_role="first"))
    assert r.status_code == 302
    feature = OptionFeature.objects.get(**{field: source})
    assert feature.class_role == "first"
    html = c.get(url("edit", club, "classes", source, feature.pk)).content.decode()
    assert '<option value="first" selected>' in html


def test_species_feature_with_role_refused(club, club_admin, login, sources):
    source, _field = sources["species"]
    r = login(club_admin).post(
        url("create", club, "species", source), post_data(class_role="first")
    )
    assert r.status_code == 200
    assert "A class role is only on a class feature." in r.content.decode()
    assert not OptionFeature.objects.exists()


def test_select_only_on_class_form(club, club_admin, login, sources):
    c = login(club_admin)
    species, _ = sources["species"]
    klass, _ = sources["classes"]
    assert "id_class_role" not in c.get(url("create", club, "species", species)).content.decode()
    html = c.get(url("create", club, "classes", klass)).content.decode()
    assert 'id="id_class_role"' in html and HELP in html


def test_list_badge_only_when_not_any(club, club_admin, login, sources):
    klass, field = sources["classes"]
    make(club, field, klass, name="Saves", class_role="first")
    make(club, field, klass, name="Plain")
    html = login(club_admin).get(url("list", club, "classes", klass)).content.decode()
    assert html.count("First class only") == 1
    assert "Any class level" not in html
