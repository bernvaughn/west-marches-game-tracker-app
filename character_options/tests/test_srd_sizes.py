"""Tests for the SRD species size fill."""

import io

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_options.models import Species
from character_options.services import seed_default_options
from character_options.srd.sizes import SRD_SIZES, sizes_for
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U846")]


def _sizes(club):
    return {s.name: s.sizes for s in Species.objects.for_club(club)}


def _old_club(club, edition):
    """Seed a club the way the previous release did: species with no sizes."""
    club.rules_edition = edition
    club.save()
    seed_default_options(club)
    Species.objects.for_club(club).update(sizes=[])


def test_data_and_lookup():
    assert sizes_for(" gnome ", "2014") == ["small"]
    assert sizes_for("Human", "2014") == ["medium"]
    assert sizes_for("Human", "2024") == ["small", "medium"]
    assert sizes_for("Goliath", "2014") == ["medium"]
    assert sizes_for("Aasimar", "2024") is None
    assert set(SRD_SIZES) == {"2014", "2024"}
    sizes_for("Gnome", "2024").append("large")
    assert sizes_for("Gnome", "2024") == ["small"]


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_seed_fills_by_club_edition(club, edition):
    _old_club(club, edition)
    report = seed_srd_features(club)
    sizes = _sizes(club)
    assert report.filled_sizes == len([v for v in sizes.values() if v])
    assert sizes["Gnome"] == sizes["Halfling"] == ["small"]
    assert sizes["Dwarf"] == ["medium"]
    assert sizes["Human"] == (["medium"] if edition == "2014" else ["small", "medium"])
    assert sizes["Goliath"] == ["medium"]
    assert sizes["Aasimar"] == []


def test_tagged_row_gets_its_own_edition(club):
    _old_club(club, "2024")
    Species.objects.filter(club=club, name="Human").update(edition="2014")
    seed_srd_features(club)
    assert _sizes(club)["Human"] == ["medium"]


def test_club_size_stays_and_archived_is_filled(club):
    _old_club(club, "2024")
    Species.objects.filter(club=club, name="Elf").update(sizes=["large"])
    Species.objects.filter(club=club, name="Dwarf").update(is_active=False)
    Species.objects.create(club=club, name="Custom")
    seed_srd_features(club)
    sizes = _sizes(club)
    assert sizes["Elf"] == ["large"]
    assert sizes["Dwarf"] == ["medium"]
    assert sizes["Custom"] == []


def test_second_run_fills_nothing_and_dry_run_writes_nothing(club):
    _old_club(club, "2024")
    assert seed_srd_features(club, apply=False).filled_sizes > 0
    assert set(map(tuple, _sizes(club).values())) == {()}
    assert seed_srd_features(club).filled_sizes > 0
    assert seed_srd_features(club).filled_sizes == 0


def test_new_club_has_every_srd_species_size(club):
    seed_new_club(club)
    sizes = _sizes(club)
    for name, value in sizes.items():
        assert value == (sizes_for(name, "2024") or [])
    assert sizes["Goliath"] == ["medium"]
    assert sizes["Aasimar"] == []


def test_command_reports_and_records(club):
    _old_club(club, "2024")
    out = io.StringIO()
    call_command("seed_srd_features", club=club.slug, apply=True, stdout=out)
    assert "Filled sizes: " in out.getvalue()
    assert "Filled sizes: 0" not in out.getvalue()
    assert ClubCatchUp.objects.filter(club=club, key="srd_species_sizes").exists()
