"""Weapon Mastery picks on the SRD class features."""

import pytest

from accounts.club_seeding import seed_new_club
from character_build import build
from character_options import rules
from character_options.models import CharacterClass, OptionFeature
from character_options.srd_seed import seed_srd_features


@pytest.fixture
def mastery_features(club):
    report = seed_new_club(club)["srd_features"]
    assert not report.conflicts
    return OptionFeature.objects.filter(club=club, name="Weapon Mastery")


@pytest.mark.story("U857")
def test_new_club_gets_srd_weapon_mastery(mastery_features):
    assert not mastery_features.exclude(edition="2024", choice_kind="mastery").exists()
    expected = {
        "Barbarian": ("table", 0, ["simple_melee", "martial_melee"]),
        "Fighter": ("table", 0, []),
        "Paladin": ("fixed", 2, []),
        "Ranger": ("fixed", 2, []),
        "Rogue": ("fixed", 2, []),
    }
    assert mastery_features.count() == len(expected)
    for feature in mastery_features.select_related("character_class"):
        assert (
            feature.choice_count_kind,
            feature.choice_count,
            feature.choice_from,
        ) == expected[feature.character_class.name]
        assert not rules.feature_field_errors(vars(feature))


@pytest.mark.story("U857")
@pytest.mark.parametrize(("edition", "expected_slots"), [("2024", 4), ("2014", 0)])
def test_seeded_fighter_mastery_slots(mastery_features, character, edition, expected_slots):
    character.class_option = CharacterClass.objects.get(club=character.club, name="Fighter")
    character.level = 4
    character.rules_edition = edition
    character.save()
    slots = [
        slot for slot in build.choice_slots(character) if slot.feature.choice_kind == "mastery"
    ]
    assert len(slots) == expected_slots
    if edition == "2014":
        assert not mastery_features.filter(edition="2014").exists()


@pytest.mark.story("U857")
def test_existing_club_fills_only_unedited_blank_mastery(club, mastery_features):
    mastery_features.update(
        choice_kind="", choice_count=0, choice_count_kind="fixed", choice_from=[]
    )
    mastery_features.filter(character_class__name="Fighter").update(level_table={})
    mastery_features.filter(character_class__name="Paladin").update(srd_edited=True)
    mastery_features.filter(character_class__name="Ranger").update(
        choice_kind="mastery", choice_count=1, choice_from=["simple_ranged"]
    )
    mastery_features.filter(character_class__name="Rogue").update(is_srd=False)

    report = seed_srd_features(club)
    assert not report.conflicts
    assert "  Class: Fighter: filled weapon mastery choice for Weapon Mastery" in report.lines
    fighter = mastery_features.get(character_class__name="Fighter")
    assert fighter.choice_kind == "mastery"
    assert fighter.choice_count_kind == "table"
    assert build.choice_count_at(fighter, 4) == 4
    assert mastery_features.get(character_class__name="Paladin").choice_kind == ""
    assert mastery_features.get(character_class__name="Rogue").choice_kind == ""
    ranger = mastery_features.get(character_class__name="Ranger")
    assert ranger.choice_count == 1
    assert ranger.choice_from == ["simple_ranged"]
    assert seed_srd_features(club).filled == 0


@pytest.mark.story("U857")
def test_mastery_catch_up_reports_invalid_table_without_filling(club, mastery_features):
    fighter = mastery_features.get(character_class__name="Fighter")
    fighter.choice_kind = ""
    fighter.choice_count_kind = "fixed"
    fighter.level_table["rows"][0]["values"][0] = "invalid"
    fighter.save(update_fields=["choice_kind", "choice_count_kind", "level_table"])

    report = seed_srd_features(club)
    assert any(line.startswith("Class: Fighter / Weapon Mastery:") for line in report.conflicts)
    fighter.refresh_from_db()
    assert fighter.choice_kind == ""
    assert fighter.choice_count_kind == "fixed"
