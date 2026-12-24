"""The SRD multiclass traits and 2014 species weapon features hold weapon training effects."""

import pytest
from django.core.management import call_command

from character_build.attacks import attack_rows
from character_options.effects import effect_errors
from character_options.models import CharacterClass, OptionFeature, Species
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp
from items.models import Item
from ledger.services import Line, record
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U837")]

EXPECTED = [
    ("Multiclass Barbarian Traits", "2024", ["martial"]),
    ("Multiclass Fighter Traits", "2024", ["martial"]),
    ("Multiclass Paladin Traits", "2024", ["martial"]),
    ("Multiclass Ranger Traits", "2024", ["martial"]),
    ("Multiclass Wizard Traits", "2024", []),
    ("Multiclass Barbarian Traits", "2014", ["simple", "martial"]),
    ("Multiclass Fighter Traits", "2014", ["simple", "martial"]),
    ("Multiclass Paladin Traits", "2014", ["simple", "martial"]),
    ("Multiclass Ranger Traits", "2014", ["simple", "martial"]),
    ("Multiclass Monk Traits", "2014", ["simple", "shortsword"]),
    ("Multiclass Warlock Traits", "2014", ["simple"]),
    ("Multiclass Bard Traits", "2014", []),
    ("Multiclass Wizard Traits", "2014", []),
    (
        "Dwarven Combat Training",
        "2014",
        ["battleaxe", "handaxe", "light_hammer", "warhammer"],
    ),
    (
        "Elf Weapon Training (High Elf)",
        "2014",
        ["longsword", "shortsword", "shortbow", "longbow"],
    ),
]


def _row(club, name, edition):
    return OptionFeature.objects.get(club=club, name=name, edition=edition, is_srd=True)


def _keys(row):
    return [e["key"] for e in row.effects if e["target"] == "weapon_training"]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


@pytest.mark.parametrize(("name", "edition", "keys"), EXPECTED)
def test_seeded_row_holds_the_effects(seeded, name, edition, keys):
    row = _row(seeded, name, edition)
    assert _keys(row) == keys
    assert all(e["amount"] == "proficient" for e in row.effects)
    assert effect_errors(row.effects, source_kind="feature") == []


def test_blank_rows_are_filled_again(seeded):
    row = _row(seeded, "Multiclass Fighter Traits", "2024")
    row.effects = []
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert _keys(row) == ["martial"]


def test_edited_row_keeps_its_value(seeded):
    row = _row(seeded, "Multiclass Fighter Traits", "2024")
    row.effects = []
    row.srd_edited = True
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects == []


def test_seed_command_records_the_catch_up(seeded):
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert ClubCatchUp.objects.filter(club=seeded, key="srd_multiclass_weapon_training").exists()


def _weapon(club, name, category):
    return Item.objects.create(
        club=club, name=name, weapon_category=category, damage_dice="1d8", damage_type="slashing"
    )


def _hero(character, cls):
    character.level = 1
    character.strength = 16
    character.class_option = cls
    character.save()
    return character


def _plain_class(club, *keys):
    cls = CharacterClass.objects.create(club=club, name="Plain")
    if keys:
        OptionFeature.objects.create(
            club=club,
            character_class=cls,
            name="Training",
            level=1,
            effects=[
                {"id": f"t{i}", "target": "weapon_training", "key": k, "amount": "proficient"}
                for i, k in enumerate(keys)
            ],
        )
    return cls


def test_high_elf_without_class_training_keeps_old_numbers(seeded, character):
    club = seeded
    species = Species.objects.create(club=club, name="High Elf")
    OptionFeature.objects.create(
        club=club,
        species=species,
        name="Elf Weapon Training (High Elf)",
        level=1,
        effects=_row(club, "Elf Weapon Training (High Elf)", "2014").effects,
    )
    _hero(character, _plain_class(club))
    character.species_option = species
    character.save()
    record(character, "award", [Line(item=_weapon(club, "Longsword", "martial_melee"), quantity=1)])
    (row,) = attack_rows(character)
    assert row.working == "Strength +3, proficiency +2"


def test_added_class_trait_without_class_training_keeps_old_numbers(seeded, character):
    club = seeded
    _hero(character, _plain_class(club))
    fighter = _row(club, "Multiclass Fighter Traits", "2024").character_class
    CharacterAddedClass.objects.create(
        character=character, character_class=fighter, levels=1, position=1
    )
    record(character, "award", [Line(item=_weapon(club, "Longsword", "martial_melee"), quantity=1)])
    (row,) = attack_rows(character)
    assert row.working == "Strength +3, proficiency +2"
