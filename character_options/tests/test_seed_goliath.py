"""Tests for the Goliath species: new clubs and the seed_srd_features catch-up."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_options.models import OptionFeature, Species
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U334")]


def _goliaths(club):
    return Species.objects.for_club(club).filter(name__iexact="Goliath")


def test_new_club_has_goliath(club):
    seed_new_club(club)
    assert _goliaths(club).count() == 1
    assert OptionFeature.objects.for_club(club).filter(species__name="Goliath").exists()


def test_catch_up_creates_once(club):
    seed_new_club(club)
    _goliaths(club).delete()
    report = seed_srd_features(club, apply=False)
    assert report.created_species == ["Goliath"]
    assert not _goliaths(club).exists()

    report = seed_srd_features(club, apply=True)
    assert report.created_species == ["Goliath"]
    assert _goliaths(club).count() == 1
    assert OptionFeature.objects.for_club(club).filter(species__name="Goliath").exists()

    report = seed_srd_features(club, apply=True)
    assert report.created_species == []
    assert report.total_added == 0
    assert _goliaths(club).count() == 1


def test_command_dry_run_says_created(club):
    seed_new_club(club)
    _goliaths(club).delete()
    out = StringIO()
    call_command("seed_srd_features", club=club.slug, stdout=out)
    assert "created species Goliath" in out.getvalue()
    assert not _goliaths(club).exists()


@pytest.mark.parametrize("name,active", [("goliath", True), ("Goliath", False)])
def test_existing_goliath_left_alone(club, name, active):
    seed_new_club(club)
    _goliaths(club).delete()
    Species.objects.create(club=club, name=name, is_active=active)
    report = seed_srd_features(club, apply=True)
    assert report.created_species == []
    species = _goliaths(club).get()
    assert (species.name, species.is_active) == (name, active)
    assert OptionFeature.objects.for_club(club).filter(species=species).exists()


def test_renamed_species_not_recreated(club):
    seed_new_club(club)
    Species.objects.for_club(club).filter(name="Elf").update(name="Elves")
    report = seed_srd_features(club, apply=True)
    assert "Species: Elf" in report.no_match
    assert not Species.objects.for_club(club).filter(name="Elf").exists()
