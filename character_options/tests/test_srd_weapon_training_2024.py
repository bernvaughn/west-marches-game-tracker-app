"""The 2024 SRD Core Traits rows hold weapon training for attack rows."""

import pytest
from django.core.management import call_command

from character_build.attacks import attack_rows
from character_options.effects import effect_errors
from character_options.models import FeatureOption, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp
from items.models import Item
from ledger.services import Line, record
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U837")]

SIMPLE = ["simple"]
BOTH = ["simple", "martial"]
EXPECTED = {
    "Barbarian": BOTH,
    "Fighter": BOTH,
    "Paladin": BOTH,
    "Ranger": BOTH,
    "Bard": SIMPLE,
    "Cleric": SIMPLE,
    "Druid": SIMPLE,
    "Sorcerer": SIMPLE,
    "Warlock": SIMPLE,
    "Wizard": SIMPLE,
    "Monk": ["simple", "martial_light"],
    "Rogue": ["simple", "martial_finesse_or_light"],
}


def _row(club, name, edition="2024"):
    return OptionFeature.objects.get(club=club, name=name, edition=edition, is_srd=True)


def _core(club, cls):
    return _row(club, f"Core {cls} Traits")


def _keys(row):
    return [e["key"] for e in row.effects if e["target"] == "weapon_training"]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


@pytest.mark.parametrize(("cls", "keys"), EXPECTED.items())
def test_core_traits_hold_the_training(seeded, cls, keys):
    row = _core(seeded, cls)
    assert _keys(row) == keys
    assert all(e["amount"] == "proficient" for e in row.effects)
    assert effect_errors(row.effects, source_kind="feature") == []


def test_protector_and_warden_train_martial(seeded):
    for cls, pick in (("Cleric", "Protector"), ("Druid", "Warden")):
        option = _core_option(seeded, pick)
        assert [e["key"] for e in option.effects if e["target"] == "weapon_training"] == [
            "martial"
        ], cls


def _core_option(club, name):
    return FeatureOption.objects.get(feature__club=club, feature__edition="2024", name=name)


def _weapon(club, name, category, *, finesse=False):
    return Item.objects.create(
        club=club,
        name=name,
        weapon_category=category,
        damage_dice="1d8",
        damage_type="slashing",
        weapon_properties="finesse" if finesse else "",
    )


def _hero(character, club, cls):
    character.level = 1
    character.strength = 14
    character.dexterity = 14
    character.class_option = _core(club, cls).character_class
    character.save()
    return character


def _rows(character, *weapons):
    for weapon in weapons:
        record(character, "award", [Line(item=weapon, quantity=1)])
    return {r.name: r for r in attack_rows(character)}


def test_wizard_is_trained_with_a_dagger_only(seeded, character):
    _hero(character, seeded, "Wizard")
    rows = _rows(
        character,
        _weapon(seeded, "Longsword", "martial_melee"),
        _weapon(seeded, "Dagger", "simple_melee"),
    )
    assert "proficiency" not in rows["Longsword"].working
    assert "not proficient" in rows["Longsword"].working
    assert "proficiency +2" in rows["Dagger"].working


def test_rogue_is_trained_with_a_rapier_not_a_longsword(seeded, character):
    _hero(character, seeded, "Rogue")
    rows = _rows(
        character,
        _weapon(seeded, "Rapier", "martial_melee", finesse=True),
        _weapon(seeded, "Longsword", "martial_melee"),
    )
    assert "proficiency +2" in rows["Rapier"].working
    assert "not proficient" in rows["Longsword"].working


def test_wizard_with_a_fighter_level_is_trained_with_a_longsword(seeded, character):
    _hero(character, seeded, "Wizard")
    CharacterAddedClass.objects.create(
        character=character,
        character_class=_core(seeded, "Fighter").character_class,
        levels=1,
        position=1,
    )
    rows = _rows(character, _weapon(seeded, "Longsword", "martial_melee"))
    assert "proficiency +2" in rows["Longsword"].working


def test_blank_rows_are_filled_again(seeded):
    row = _core(seeded, "Wizard")
    row.effects = []
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert _keys(row) == ["simple"]


def test_edited_row_keeps_its_value(seeded):
    row = _core(seeded, "Wizard")
    row.effects = []
    row.srd_edited = True
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects == []


def test_seed_command_records_the_catch_up(seeded):
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert ClubCatchUp.objects.filter(club=seeded, key="srd_weapon_training_2024").exists()
