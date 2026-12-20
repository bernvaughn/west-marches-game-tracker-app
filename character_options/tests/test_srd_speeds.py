"""Tests for the SRD species speed fill."""

import io

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_options.models import Species
from character_options.services import seed_default_options
from character_options.srd.speeds import SRD_SPEEDS, speed_for
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U831")]


def _speeds(club):
    return {s.name: s.speed for s in Species.objects.for_club(club)}


def _old_club(club, edition):
    """Seed a club the way the previous release did: species with no speed."""
    club.rules_edition = edition
    club.save()
    seed_default_options(club)
    Species.objects.for_club(club).update(speed=None)


def test_data_and_lookup():
    assert speed_for(" dwarf ", "2014") == 25
    assert speed_for("Dwarf", "2024") == 30
    assert speed_for("Goliath", "2014") == 35
    assert speed_for("Half-Orc", "2024") == 30
    assert speed_for("Aasimar", "2024") is None
    assert set(SRD_SPEEDS) == {"2014", "2024"}


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_seed_fills_by_club_edition(club, edition):
    _old_club(club, edition)
    report = seed_srd_features(club)
    speeds = _speeds(club)
    assert report.filled_speeds == len([v for v in speeds.values() if v is not None])
    assert speeds["Dwarf"] == (25 if edition == "2014" else 30)
    assert speeds["Gnome"] == speeds["Halfling"] == speeds["Dwarf"]
    assert speeds["Goliath"] == 35
    assert speeds["Human"] == 30
    assert speeds["Aasimar"] is None


def test_tagged_row_gets_its_own_edition(club):
    _old_club(club, "2024")
    Species.objects.filter(club=club, name="Dwarf").update(edition="2014")
    seed_srd_features(club)
    assert _speeds(club)["Dwarf"] == 25


def test_club_speed_stays_and_archived_is_filled(club):
    _old_club(club, "2024")
    Species.objects.filter(club=club, name="Elf").update(speed=35)
    Species.objects.filter(club=club, name="Human").update(is_active=False)
    Species.objects.create(club=club, name="Custom")
    seed_srd_features(club)
    speeds = _speeds(club)
    assert speeds["Elf"] == 35
    assert speeds["Human"] == 30
    assert speeds["Custom"] is None


def test_second_run_fills_nothing_and_dry_run_writes_nothing(club):
    _old_club(club, "2024")
    assert seed_srd_features(club, apply=False).filled_speeds > 0
    assert set(_speeds(club).values()) == {None}
    assert seed_srd_features(club).filled_speeds > 0
    assert seed_srd_features(club).filled_speeds == 0


def test_new_club_has_every_srd_species_speed(club):
    seed_new_club(club)
    speeds = _speeds(club)
    for name, speed in speeds.items():
        assert speed == speed_for(name, "2024") or name == "Aasimar"
    assert speeds["Goliath"] == 35
    assert all(speeds[n] is not None for n in speeds if n != "Aasimar")


def test_command_reports_and_records(club):
    _old_club(club, "2024")
    out = io.StringIO()
    call_command("seed_srd_features", club=club.slug, apply=True, stdout=out)
    assert "Filled speeds: " in out.getvalue()
    assert "Filled speeds: 0" not in out.getvalue()
    assert ClubCatchUp.objects.filter(club=club, key="srd_species_speeds").exists()
