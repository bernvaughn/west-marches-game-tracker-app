"""Tests for the SRD mark on species, classes and backgrounds."""

import importlib

import pytest
from django.apps import apps
from django.urls import reverse

from character_options.models import Background, CharacterClass, Species
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U712")]


def _marked(model, club):
    return set(model.objects.for_club(club).filter(is_srd=True).values_list("name", flat=True))


def test_seed_marks_only_srd_names(club):
    seed_default_options(club)
    assert len(_marked(CharacterClass, club)) == 12
    species = _marked(Species, club)
    assert "Elf" in species and "Goliath" in species and "Aasimar" not in species
    assert len(species) == 11
    assert _marked(Background, club) == {"Acolyte", "Criminal", "Sage", "Soldier"}


def test_goliath_catch_up_marks_goliath(club):
    seed_default_options(club)
    Species.objects.for_club(club).filter(name="Goliath").delete()
    seed_srd_features(club, apply=True)
    assert Species.objects.for_club(club).get(name="Goliath").is_srd


def test_migration_marks_existing_rows_by_name(club):
    for model, name in [
        (Species, "elf"),
        (Species, "Aasimar"),
        (CharacterClass, "Wizard"),
        (CharacterClass, "Homebrew"),
        (Background, "SAGE"),
        (Background, "Artisan"),
    ]:
        model.objects.create(club=club, name=name)
    module = importlib.import_module("character_options.migrations.0011_option_is_srd")
    module.mark_srd(apps, None)
    assert _marked(Species, club) == {"elf"}
    assert _marked(CharacterClass, club) == {"Wizard"}
    assert _marked(Background, club) == {"SAGE"}


def test_species_list_shows_badge_and_credit(club, club_admin, login):
    seed_default_options(club)
    url = reverse("character_options:list", kwargs={"club_slug": club.slug, "kind": "species"})
    html = login(club_admin).get(url).content.decode()
    assert html.count(">SRD<") == 11
    assert "Creative Commons" in html or "CC BY" in html or "System Reference Document" in html
