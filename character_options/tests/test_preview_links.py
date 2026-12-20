"""Tests for the "Preview this option" links on the option pages."""

from urllib.parse import parse_qs, urlparse

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from character_build.preview_links import preview_url
from character_options.models import (
    Background,
    CharacterClass,
    OptionFeature,
    Species,
    Subclass,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U826")]


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard", sort_order=1)


@pytest.fixture
def evoker(club, wizard):
    return Subclass.objects.create(club=club, character_class=wizard, name="Evoker")


def params(url):
    return parse_qs(urlparse(url).query)


def test_class_opens_at_level_one(club, wizard):
    assert params(preview_url(club, wizard))["class"] == [f"{wizard.pk}:1"]


def test_subclass_uses_choice_feature_level(club, wizard, evoker):
    OptionFeature.objects.create(
        club=club,
        character_class=wizard,
        name="Pick",
        level=2,
        choice_kind="subclass",
        choice_count=1,
    )
    assert params(preview_url(club, evoker))["class"] == [f"{wizard.pk}:2:{evoker.pk}"]


def test_subclass_without_choice_feature_uses_level_three(club, wizard, evoker):
    assert params(preview_url(club, evoker))["class"] == [f"{wizard.pk}:3:{evoker.pk}"]


def test_class_feature_and_subclass_feature(club, wizard, evoker):
    cf = OptionFeature.objects.create(club=club, character_class=wizard, name="A", level=5)
    sf = OptionFeature.objects.create(club=club, subclass=evoker, name="B", level=6)
    low = OptionFeature.objects.create(club=club, subclass=evoker, name="C", level=1)
    assert params(preview_url(club, cf))["class"] == [f"{wizard.pk}:5"]
    assert params(preview_url(club, sf))["class"] == [f"{wizard.pk}:6:{evoker.pk}"]
    assert params(preview_url(club, low))["class"] == [f"{wizard.pk}:3:{evoker.pk}"]


def test_species_and_background_use_first_active_class(club, wizard):
    CharacterClass.objects.create(club=club, name="Archived", sort_order=0, is_active=False)
    CharacterClass.objects.create(club=club, name="Old", sort_order=0, edition="2014")
    elf = Species.objects.create(club=club, name="Elf")
    sage = Background.objects.create(club=club, name="Sage")
    feat = OptionFeature.objects.create(club=club, species=elf, name="Sight", level=4)
    p = params(preview_url(club, elf))
    assert p["species"] == [str(elf.pk)]
    assert p["class"] == [f"{wizard.pk}:1"]
    assert params(preview_url(club, sage))["background"] == [str(sage.pk)]
    assert params(preview_url(club, feat))["class"] == [f"{wizard.pk}:4"]


def test_option_edition_is_carried_and_filters_first_class(club, wizard):
    old = CharacterClass.objects.create(club=club, name="Old", sort_order=0, edition="2014")
    elf = Species.objects.create(club=club, name="Elf14", edition="2014")
    p = params(preview_url(club, elf))
    assert p["edition"] == ["2014"]
    assert p["class"] == [f"{old.pk}:1"]


def test_unknown_object_raises(club):
    with pytest.raises(TypeError):
        preview_url(club, object())


def test_option_pages_have_links_and_urls_open(club, club_admin, login, wizard, evoker):
    elf = Species.objects.create(club=club, name="Elf", is_active=False)
    sage = Background.objects.create(club=club, name="Sage")
    old = CharacterClass.objects.create(club=club, name="Retired", is_active=False)
    feature = OptionFeature.objects.create(club=club, character_class=wizard, name="Spark", level=2)
    OptionFeature.objects.create(
        club=club,
        character_class=wizard,
        name="Pick",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    c = login(club_admin)
    pages = [
        (reverse("character_options:list", args=[club.slug, "species"]), "Elf"),
        (reverse("character_options:list", args=[club.slug, "classes"]), "Retired"),
        (reverse("character_options:list", args=[club.slug, "backgrounds"]), "Sage"),
        (reverse("character_options:subclass_list", args=[club.slug, wizard.pk]), "Evoker"),
        (
            reverse("character_options:feature_list", args=[club.slug, "classes", wizard.pk]),
            "Spark",
        ),
    ]
    for page, name in pages:
        html = c.get(page).content.decode()
        assert f'aria-label="Preview {name}"' in html
    for obj, check in [
        (elf, lambda r: r.context["form"].initial["species"] in (elf.pk, str(elf.pk))),
        (sage, lambda r: r.context["form"].initial["background"] in (sage.pk, str(sage.pk))),
        (old, lambda r: r.context["sheet"].class_levels[0]["class_id"] == old.pk),
        (evoker, lambda r: r.context["sheet"].class_levels[0]["subclass_id"] == evoker.pk),
        (feature, lambda r: r.context["sheet"].class_levels[0]["level"] == 2),
    ]:
        response = c.get(preview_url(club, obj))
        assert response.status_code == 200
        assert check(response)


def test_feature_list_queries_stay_flat(club, club_admin, login, wizard, evoker):
    url = reverse("character_options:feature_list", args=[club.slug, "subclasses", evoker.pk])
    c = login(club_admin)
    OptionFeature.objects.create(club=club, subclass=evoker, name="F0", level=3)
    c.get(url)
    with CaptureQueriesContext(connection) as few:
        c.get(url)
    for i in range(1, 6):
        OptionFeature.objects.create(club=club, subclass=evoker, name=f"F{i}", level=3 + i)
    with CaptureQueriesContext(connection) as many:
        c.get(url)
    assert len(many) == len(few)
