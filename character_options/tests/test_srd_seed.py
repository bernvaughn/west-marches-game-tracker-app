"""Tests for the SRD feature seeder, its command and new-club seeding."""

from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.club_seeding import seed_new_club
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.services import seed_default_options
from character_options.srd import (
    SrdBackground,
    SrdClass,
    SrdFeat,
    SrdFeature,
    SrdOption,
    SrdSpecies,
    SrdSubclass,
)
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U333")]

FAKE = SimpleNamespace(
    CLASSES=(
        SrdClass(
            "Fighter",
            features=(
                SrdFeature(
                    "Fighting Style",
                    1,
                    "Pick a style.",
                    choice_kind="option",
                    choice_count=1,
                    options=(SrdOption("Archery", "Bows."), SrdOption("Defense", "Armor.")),
                ),
                SrdFeature(
                    "Fighter Subclass", 3, "Pick one.", choice_kind="subclass", choice_count=1
                ),
            ),
            subclasses=(
                SrdSubclass(
                    "Champion", "A fighter.", (SrdFeature("Improved Critical", 3, "19-20."),)
                ),
            ),
        ),
    ),
    SPECIES=(SrdSpecies("Elf", (SrdFeature("Keen Senses", 1, "Sharp."),)),),
    BACKGROUNDS=(SrdBackground("Sage", (SrdFeature("Researcher", 1, "Look it up."),)),),
    FEATS=(SrdFeat("Alert", "origin", "Initiative."),),
)


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr("character_options.srd_seed.iter_srd_modules", lambda: [FAKE])


@pytest.fixture
def opts(club):
    return (
        CharacterClass.objects.create(club=club, name="Fighter"),
        Species.objects.create(club=club, name="Elf"),
        Background.objects.create(club=club, name="Sage"),
    )


def _counts(club):
    return (
        OptionFeature.objects.filter(club=club).count(),
        FeatureOption.objects.filter(feature__club=club).count(),
        Subclass.objects.filter(club=club).count(),
        Feat.objects.filter(club=club).count(),
    )


def test_adds_once(club, opts, fake):
    report = seed_srd_features(club)
    assert report.added == {"features": 5, "options": 2, "subclasses": 1, "feats": 1}
    assert _counts(club) == (5, 2, 1, 1)
    assert not OptionFeature.objects.filter(club=club, is_srd=False).exists()
    assert Subclass.objects.get(club=club).is_srd
    assert Feat.objects.get(club=club).is_srd


def test_second_run_adds_nothing(club, opts, fake):
    seed_srd_features(club)
    before = _counts(club)
    report = seed_srd_features(club)
    assert report.total_added == 0
    assert report.skipped > 0
    assert _counts(club) == before


def test_edited_feature_kept(club, opts, fake):
    seed_srd_features(club)
    OptionFeature.objects.filter(club=club, name="Fighting Style").update(
        description="Mine", level=2
    )
    OptionFeature.objects.filter(club=club, name="Keen Senses").delete()
    report = seed_srd_features(club)
    assert report.added["features"] == 1
    edited = OptionFeature.objects.get(club=club, name="Fighting Style")
    assert (edited.description, edited.level) == ("Mine", 2)
    assert OptionFeature.objects.filter(club=club, name="Keen Senses").exists()


def test_renamed_class_gets_nothing_and_case_ignored(club, fake):
    cls = CharacterClass.objects.create(club=club, name="Warrior")
    report = seed_srd_features(club)
    assert "Class: Fighter" in report.no_match
    assert not OptionFeature.objects.filter(character_class=cls).exists()
    cls.name = "fighter"
    cls.save()
    assert seed_srd_features(club).added["features"] == 3


def test_archived_class_still_seeded(club, fake):
    CharacterClass.objects.create(club=club, name="Fighter", is_active=False)
    assert seed_srd_features(club).added["features"] == 3


def test_dry_run_writes_nothing(club, opts, fake):
    dry = seed_srd_features(club, apply=False)
    assert _counts(club) == (0, 0, 0, 0)
    assert dry.added == seed_srd_features(club).added


def test_existing_subclass_choice_conflicts(club, opts, fake):
    OptionFeature.objects.create(
        club=club,
        character_class=opts[0],
        name="Choose a Path",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    report = seed_srd_features(club)
    assert len(report.conflicts) == 1
    assert not OptionFeature.objects.filter(club=club, name="Fighter Subclass").exists()


def test_new_club_seeded(club, fake, monkeypatch):
    monkeypatch.setattr(
        "accounts.club_seeding.seed_default_options",
        lambda c: CharacterClass.objects.create(club=c, name="Fighter"),
    )
    result = seed_new_club(club)
    assert result["srd_features"].added["features"] == 3
    assert OptionFeature.objects.filter(club=club, name="Fighting Style").exists()


def test_command(club, other_club, opts, fake):
    call_command("seed_srd_features", "--club", club.slug)
    assert _counts(club) == (0, 0, 0, 0)
    call_command("seed_srd_features", "--club", club.slug, "--apply")
    assert _counts(club) == (5, 2, 1, 1)
    CharacterClass.objects.create(club=other_club, name="Fighter")
    call_command("seed_srd_features", "--all", "--apply")
    assert OptionFeature.objects.filter(club=other_club, name="Fighting Style").exists()
    with pytest.raises(CommandError):
        call_command("seed_srd_features", "--club", "nope")


def test_real_data_smoke(club):
    seed_default_options(club)
    first = seed_srd_features(club)
    assert first.conflicts == []
    assert OptionFeature.objects.filter(club=club, is_srd=True).exists()
    assert seed_srd_features(club).total_added == 0
