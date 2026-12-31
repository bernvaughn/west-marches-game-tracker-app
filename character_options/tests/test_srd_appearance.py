"""Tests for the SRD species usual height and weight fill."""

import datetime
import io

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from character_options.models import Species
from character_options.services import seed_default_options
from character_options.srd.appearance import SRD_APPEARANCE, appearance_for
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2415")]

FIELDS = (
    "usual_height_min_in",
    "usual_height_max_in",
    "usual_weight_min_lb",
    "usual_weight_max_lb",
)


def _ranges(club):
    return {s.name: tuple(getattr(s, f) for f in FIELDS) for s in Species.objects.for_club(club)}


def _old_club(club, edition="2024"):
    """Seed a club the way the previous release did: species with no ranges."""
    club.rules_edition = edition
    club.save()
    seed_default_options(club)
    Species.objects.for_club(club).update(**{f: None for f in FIELDS})


def test_data_and_lookup():
    assert appearance_for(" dwarf ", "2014") == (48, 60, 130, 170)
    assert appearance_for("Human", "2024") == (24, 84, 30, 250)
    assert appearance_for("Goliath", "2014") == (84, 96, 280, 400)
    assert appearance_for("Half-Orc", "2024") == (60, 78, 150, 260)
    assert appearance_for("Custom", "2024") is None
    assert set(SRD_APPEARANCE) == {"2014", "2024"}
    for table in SRD_APPEARANCE.values():
        for lo_h, hi_h, lo_w, hi_w in table.values():
            assert 0 < lo_h <= hi_h
            assert 0 < lo_w <= hi_w


def test_new_club_has_ranges_on_every_seeded_species(club):
    seed_new_club(club)
    ranges = _ranges(club)
    assert len(ranges) == 12
    assert all(None not in value for value in ranges.values())


def test_catch_up_fills_species_with_no_ranges(club):
    _old_club(club)
    report = seed_srd_features(club)
    ranges = _ranges(club)
    assert report.filled_appearance == 12
    assert ranges["Dwarf"] == (48, 60, 130, 170)
    assert ranges["Aasimar"] == (60, 78, 110, 220)
    assert any("Dwarf: filled usual height and weight" in line for line in report.lines)


def test_tagged_row_gets_its_own_edition(club):
    _old_club(club, "2024")
    Species.objects.filter(club=club, name="Human").update(edition="2014")
    seed_srd_features(club)
    assert _ranges(club)["Human"] == (60, 78, 110, 220)


def test_club_range_stays_and_archived_is_filled(club):
    _old_club(club)
    Species.objects.filter(club=club, name="Elf").update(usual_weight_max_lb=99)
    Species.objects.filter(club=club, name="Dwarf").update(is_active=False)
    seed_srd_features(club)
    ranges = _ranges(club)
    assert ranges["Elf"] == (None, None, None, 99)
    assert ranges["Dwarf"] == (48, 60, 130, 170)


def test_edited_srd_species_with_no_ranges_is_left_alone(club):
    _old_club(club)
    Species.objects.filter(club=club, name="Gnome").update(is_srd=True, srd_edited=True)
    seed_srd_features(club)
    assert _ranges(club)["Gnome"] == (None, None, None, None)


def test_second_run_fills_nothing_and_dry_run_writes_nothing(club):
    _old_club(club)
    assert seed_srd_features(club, apply=False).filled_appearance == 12
    assert set(_ranges(club).values()) == {(None, None, None, None)}
    assert seed_srd_features(club).filled_appearance == 12
    assert seed_srd_features(club).filled_appearance == 0


def test_command_reports_and_records(club):
    _old_club(club)
    out = io.StringIO()
    call_command("seed_srd_features", club=club.slug, apply=True, stdout=out)
    assert "Filled usual height and weight: 12" in out.getvalue()
    assert ClubCatchUp.objects.filter(club=club, key="srd_species_appearance").exists()


def test_catch_up_report_lists_entry_for_older_club(club):
    Club.objects.filter(pk=club.pk).update(
        created=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    )
    out = io.StringIO()
    call_command("catch_up_report", "--club", club.slug, stdout=out)
    assert "Usual height and weight on species" in out.getvalue()
