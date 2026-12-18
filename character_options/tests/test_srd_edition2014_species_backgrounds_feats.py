"""Tests for the 2014 SRD species, Acolyte and Grappler data module."""

import pytest

from accounts.models import Club
from character_options.models import Background, Feat, OptionFeature, Species
from character_options.services import seed_default_options
from character_options.srd import edition2014_species_backgrounds_feats as data
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.django_db

SPECIES_NAMES = [
    "Dwarf",
    "Elf",
    "Halfling",
    "Human",
    "Dragonborn",
    "Gnome",
    "Half-Elf",
    "Half-Orc",
    "Tiefling",
]
BOTH = {"Half-Elf", "Half-Orc"}


@pytest.fixture
def club():
    club = Club.objects.create(name="Edition 2014 Club")
    seed_default_options(club)
    return club


def _names(species):
    return {f.name for f in species.features}


def _snapshot_2024(club):
    features = OptionFeature.objects.for_club(club).filter(edition="2024")
    feats = Feat.objects.for_club(club).filter(edition="2024")
    return (
        sorted(features.values_list("name", "edition", "description", "level")),
        sorted(feats.values_list("name", "edition", "description", "category")),
    )


@pytest.mark.story("U372")
def test_data_shape():
    assert data.EDITION == "2014"
    assert [s.name for s in data.SPECIES] == SPECIES_NAMES
    for species in data.SPECIES:
        assert species.edition == ("" if species.name in BOTH else None)
    for name in BOTH:
        species = next(s for s in data.SPECIES if s.name == name)
        asi = next(f for f in species.features if f.name == "Ability Score Increase")
        assert asi.edition == "2014"
    dwarf = next(s for s in data.SPECIES if s.name == "Dwarf")
    assert "Dwarven Toughness (Hill Dwarf)" in _names(dwarf)
    dragonborn = next(s for s in data.SPECIES if s.name == "Dragonborn")
    ancestry = next(f for f in dragonborn.features if f.name == "Draconic Ancestry")
    assert ancestry.choice_kind == "option"
    assert len(ancestry.options) == 10
    assert [b.name for b in data.BACKGROUNDS] == ["Acolyte"]
    assert [f.name for f in data.FEATS] == ["Grappler", "Ability Score Improvement"]
    assert srd_module_errors(data) == []


@pytest.mark.story("U372")
def test_gate_closed_adds_only_both_rows(club):
    before = OptionFeature.objects.for_club(club).filter(edition="2014").count()
    report = seed_srd_features(club, editions=("2024",))
    assert report.conflicts == []
    assert OptionFeature.objects.for_club(club).filter(edition="2014").count() == before
    assert not Feat.objects.for_club(club).filter(name="Grappler", edition="2014").exists()
    for name in BOTH:
        species = Species.objects.get(club=club, name=name)
        features = OptionFeature.objects.filter(species=species, edition="")
        assert features.exists(), name
        assert set(features.values_list("name", flat=True)) == _names(
            next(s for s in data.SPECIES if s.name == name)
        ) - {"Ability Score Increase"}
    assert not OptionFeature.objects.filter(species__name="Dwarf", edition="").exists()


@pytest.mark.story("U372")
def test_open_2014_keeps_2024_rows(club):
    seed_srd_features(club, editions=("2024",))
    snapshot = _snapshot_2024(club)
    report = seed_srd_features(club, editions=("2014",))
    assert report.conflicts == []
    assert _snapshot_2024(club) == snapshot

    darkvision = OptionFeature.objects.filter(
        species__club=club, species__name="Dwarf", name="Darkvision"
    )
    assert set(darkvision.values_list("edition", flat=True)) == {"2014", "2024"}
    skills = OptionFeature.objects.filter(
        background__club=club, background__name="Acolyte", name="Skill Proficiencies"
    )
    assert set(skills.values_list("edition", flat=True)) == {"2014", "2024"}
    assert Background.objects.filter(club=club, name="Acolyte").count() == 1
    grappler = Feat.objects.for_club(club).filter(name="Grappler")
    assert set(grappler.values_list("edition", flat=True)) == {"2014", "2024"}
    assert OptionFeature.objects.filter(
        species__club=club, species__name="Dwarf", name="Dwarven Toughness (Hill Dwarf)"
    ).exists()

    again = seed_srd_features(club, editions=("2014",))
    assert again.total_added == 0
