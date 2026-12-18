"""Tests for the SRD hit die fill."""

import io

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_options import defaults, models
from character_options.models import CharacterClass
from character_options.services import seed_default_options
from character_options.srd.hit_dice import SRD_HIT_DICE, hit_die_for
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U740")]


def _dice(club):
    return {c.name: c.hit_die for c in CharacterClass.objects.for_club(club)}


def test_data_covers_the_srd_classes_with_valid_dice():
    assert set(SRD_HIT_DICE) == set(defaults.SRD_CLASSES)
    valid = {value for value, _ in models.HIT_DICE}
    assert set(SRD_HIT_DICE.values()) <= valid
    assert hit_die_for(" fighter ") == 10
    assert hit_die_for("Pugilist") is None


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_seed_fills_all_twelve(club, edition):
    club.rules_edition = edition
    club.save()
    seed_default_options(club)
    report = seed_srd_features(club)
    assert report.filled_hit_dice == 12
    assert _dice(club) == SRD_HIT_DICE


def test_seed_fills_with_one_edition(club):
    seed_default_options(club)
    report = seed_srd_features(club, editions=("2024",))
    assert report.filled_hit_dice == 12


def test_club_values_stay_and_archived_is_filled(club):
    seed_default_options(club)
    CharacterClass.objects.filter(club=club, name="Fighter").update(hit_die=12)
    CharacterClass.objects.create(club=club, name="Pugilist")
    wizard = CharacterClass.objects.get(club=club, name="Wizard")
    wizard.hit_die = None
    wizard.archived_at = wizard.created
    wizard.save()
    seed_srd_features(club)
    dice = _dice(club)
    assert dice["Fighter"] == 12
    assert dice["Pugilist"] is None
    assert CharacterClass.objects.get(pk=wizard.pk).hit_die == 6


def test_second_run_fills_nothing_and_dry_run_writes_nothing(club):
    seed_default_options(club)
    assert seed_srd_features(club, apply=False).filled_hit_dice == 12
    assert set(_dice(club).values()) == {None}
    assert seed_srd_features(club).filled_hit_dice == 12
    assert seed_srd_features(club).filled_hit_dice == 0


def test_new_club_has_every_default_die(club):
    seed_new_club(club)
    assert _dice(club) == SRD_HIT_DICE


def test_command_reports_and_records(club):
    seed_default_options(club)
    out = io.StringIO()
    call_command("seed_srd_features", club=club.slug, apply=True, stdout=out)
    assert "Filled hit dice: 12" in out.getvalue()
    assert ClubCatchUp.objects.filter(club=club, key="srd_hit_dice").exists()
