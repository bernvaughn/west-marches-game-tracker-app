"""Tests for the SRD species, backgrounds and feats data module."""

import pytest

from character_options import rules
from character_options.srd import species_backgrounds_feats as data
from character_options.tests.test_srd_shape import srd_module_errors

SPECIES_NAMES = {
    "Dragonborn",
    "Dwarf",
    "Elf",
    "Gnome",
    "Goliath",
    "Halfling",
    "Human",
    "Orc",
    "Tiefling",
}
BACKGROUND_SKILLS = {
    "Acolyte": {"insight", "religion"},
    "Criminal": {"sleight_of_hand", "stealth"},
    "Sage": {"arcana", "history"},
    "Soldier": {"athletics", "intimidation"},
}
FEAT_NAMES = {
    "Alert",
    "Magic Initiate",
    "Savage Attacker",
    "Skilled",
    "Ability Score Improvement",
    "Grappler",
    "Archery",
    "Defense",
    "Great Weapon Fighting",
    "Two-Weapon Fighting",
    "Boon of Combat Prowess",
    "Boon of Dimensional Travel",
    "Boon of Fate",
    "Boon of Irresistible Offense",
    "Boon of Spell Recall",
    "Boon of the Night Spirit",
    "Boon of Truesight",
}


def _feature(species_name, feature_name):
    species = next(s for s in data.SPECIES if s.name == species_name)
    return next(f for f in species.features if f.name == feature_name)


@pytest.mark.story("U333")
def test_expected_names_are_present():
    assert {s.name for s in data.SPECIES} == SPECIES_NAMES
    assert {b.name for b in data.BACKGROUNDS} == set(BACKGROUND_SKILLS)
    assert {f.name for f in data.FEATS} == FEAT_NAMES


@pytest.mark.story("U333")
def test_each_background_grants_two_valid_skills():
    for background in data.BACKGROUNDS:
        granting = [f for f in background.features if f.grants_skills]
        assert len(granting) == 1, background.name
        skills = granting[0].grants_skills
        assert len(skills) == 2
        assert set(skills) <= rules.SKILL_KEYS
        assert set(skills) == BACKGROUND_SKILLS[background.name]


@pytest.mark.story("U333")
def test_feat_categories_and_repeatable():
    for feat in data.FEATS:
        assert feat.category in {"origin", "general", "fighting_style", "epic_boon"}
    repeatable = {f.name for f in data.FEATS if f.repeatable}
    assert repeatable == {"Magic Initiate", "Skilled", "Ability Score Improvement"}
    by_name = {f.name: f for f in data.FEATS}
    assert by_name["Boon of Spell Recall"].prerequisite == "Level 19+, Spellcasting Feature"
    assert by_name["Archery"].prerequisite == "Fighting Style Feature"


@pytest.mark.story("U333")
def test_species_choices():
    skillful = _feature("Human", "Skillful")
    assert (skillful.choice_kind, skillful.choice_count) == ("skill", 1)
    versatile = _feature("Human", "Versatile")
    assert (versatile.choice_kind, versatile.choice_count) == ("feat", 1)
    assert versatile.choice_from == ("origin",)
    keen = _feature("Elf", "Keen Senses")
    assert set(keen.choice_from) == {"insight", "perception", "survival"}
    expected = {
        ("Elf", "Elven Lineage"): {"Drow", "High Elf", "Wood Elf"},
        ("Gnome", "Gnomish Lineage"): {"Forest Gnome", "Rock Gnome"},
        ("Tiefling", "Fiendish Legacy"): {"Abyssal", "Chthonic", "Infernal"},
        ("Dragonborn", "Draconic Ancestry"): {
            "Black",
            "Blue",
            "Brass",
            "Bronze",
            "Copper",
            "Gold",
            "Green",
            "Red",
            "Silver",
            "White",
        },
        ("Goliath", "Giant Ancestry"): {
            "Cloud's Jaunt",
            "Fire's Burn",
            "Frost's Chill",
            "Hill's Tumble",
            "Stone's Endurance",
            "Storm's Thunder",
        },
    }
    for (species, name), options in expected.items():
        feature = _feature(species, name)
        assert feature.choice_kind == "option"
        assert feature.choice_count == 1
        assert {o.name for o in feature.options} == options


@pytest.mark.story("U333")
def test_levels_docstring_and_shape():
    assert _feature("Dragonborn", "Draconic Flight").level == 5
    assert _feature("Goliath", "Large Form").level == 5
    assert "5.2.1" in data.__doc__
    assert "CC-BY-4.0" in data.__doc__
    assert "83" in data.__doc__
    assert srd_module_errors(data) == []
