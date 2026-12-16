"""Tests for the 2014 SRD multiclass traits data module."""

import pytest

from accounts.models import Club
from character_options import rules
from character_options.models import OptionFeature
from character_options.services import seed_default_options
from character_options.srd import edition2014_multiclass_traits as data
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_shape import srd_module_errors

pytestmark = pytest.mark.django_db

NAMES = [
    "Barbarian",
    "Bard",
    "Cleric",
    "Druid",
    "Fighter",
    "Monk",
    "Paladin",
    "Ranger",
    "Rogue",
    "Sorcerer",
    "Warlock",
    "Wizard",
]
RANGER_SKILLS = {
    "animal_handling",
    "athletics",
    "insight",
    "investigation",
    "nature",
    "perception",
    "stealth",
    "survival",
}
ROGUE_SKILLS = {
    "acrobatics",
    "athletics",
    "deception",
    "insight",
    "intimidation",
    "investigation",
    "perception",
    "performance",
    "persuasion",
    "sleight_of_hand",
    "stealth",
}


@pytest.fixture
def club():
    club = Club.objects.create(name="Multiclass 2014 Club")
    seed_default_options(club)
    return club


def _rows(club, edition):
    return OptionFeature.objects.filter(
        character_class__club=club,
        name__startswith="Multiclass ",
        name__endswith=" Traits",
        edition=edition,
    )


@pytest.mark.story("U372")
def test_twelve_classes_one_added_feature_each():
    assert data.EDITION == "2014"
    assert [c.name for c in data.CLASSES] == NAMES
    for cls in data.CLASSES:
        assert cls.subclasses == ()
        (feature,) = cls.features
        assert feature.name == f"Multiclass {cls.name} Traits"
        assert feature.level == 1
        assert feature.class_role == "added"
        assert feature.grants_saves == ()
        assert len(feature.description) <= rules.SRD_SUMMARY_MAX
    assert srd_module_errors(data) == []


@pytest.mark.story("U372")
def test_skill_choices():
    by_name = {c.name: c.features[0] for c in data.CLASSES}
    assert by_name["Bard"].choice_kind == "skill"
    assert by_name["Bard"].choice_count == 1
    assert by_name["Bard"].choice_from == ()
    assert set(by_name["Ranger"].choice_from) == RANGER_SKILLS
    assert set(by_name["Rogue"].choice_from) == ROGUE_SKILLS
    for name, feature in by_name.items():
        if name not in {"Bard", "Ranger", "Rogue"}:
            assert feature.choice_kind == ""


@pytest.mark.story("U372")
def test_seed_adds_2014_rows_only_when_open(club):
    seed_srd_features(club, editions=("2024",))
    assert _rows(club, "2014").count() == 0
    rows_2024 = {r.pk: (r.name, r.description) for r in _rows(club, "2024")}
    assert len(rows_2024) == 12

    report = seed_srd_features(club, editions=("2014",))
    assert report.conflicts == []
    added = _rows(club, "2014")
    assert sorted(r.character_class.name for r in added) == sorted(NAMES)
    assert {r.class_role for r in added} == {"added"}
    assert {r.pk: (r.name, r.description) for r in _rows(club, "2024")} == rows_2024

    assert seed_srd_features(club, editions=("2014",)).total_added == 0
