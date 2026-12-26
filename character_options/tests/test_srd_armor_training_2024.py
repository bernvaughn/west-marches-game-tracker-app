"""The 2024 SRD rows hold armor and shield training."""

import datetime

import pytest
from django.core.management import call_command

from character_build.armor_training import untrained_ids
from character_options.effects import effect_errors
from character_options.models import FeatureOption, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.catch_up import missing_for
from items.models import Item
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1661")]

LMS = ["light", "medium", "shield"]
CORE = {
    "Barbarian": LMS,
    "Bard": ["light"],
    "Cleric": LMS,
    "Druid": ["light", "shield"],
    "Fighter": ["light", "medium", "heavy", "shield"],
    "Paladin": ["light", "medium", "heavy", "shield"],
    "Ranger": LMS,
    "Rogue": ["light"],
    "Warlock": ["light"],
    "Monk": [],
    "Sorcerer": [],
    "Wizard": [],
}
MULTI = {
    "Barbarian": ["shield"],
    "Bard": ["light"],
    "Cleric": LMS,
    "Druid": ["light", "shield"],
    "Fighter": LMS,
    "Paladin": LMS,
    "Ranger": LMS,
    "Rogue": ["light"],
    "Warlock": ["light"],
}


def _row(club, name):
    return OptionFeature.objects.get(club=club, name=name, edition="2024", is_srd=True)


def _armor(effects):
    return [e["key"] for e in effects if e["target"] == "armor_training"]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


@pytest.mark.parametrize(("cls", "keys"), CORE.items())
def test_core_traits_hold_the_training(seeded, cls, keys):
    row = _row(seeded, f"Core {cls} Traits")
    assert _armor(row.effects) == keys
    assert effect_errors(row.effects, source_kind="feature") == []


@pytest.mark.parametrize(("cls", "keys"), MULTI.items())
def test_multiclass_traits_hold_the_training(seeded, cls, keys):
    row = _row(seeded, f"Multiclass {cls} Traits")
    assert _armor(row.effects) == keys
    assert effect_errors(row.effects, source_kind="feature") == []


def test_protector_and_warden(seeded):
    for pick, keys in (("Protector", ["heavy"]), ("Druid Warden", ["medium"])):
        name = pick.split()[-1]
        option = FeatureOption.objects.get(feature__club=seeded, feature__edition="2024", name=name)
        assert _armor(option.effects) == keys
        assert effect_errors(option.effects, source_kind="option") == []


def _gear(club):
    return {
        "leather": Item.objects.create(
            club=club, name="Leather", armor_base_ac=11, armor_dex="full"
        ),
        "chain mail": Item.objects.create(
            club=club, name="Chain Mail", armor_base_ac=16, armor_dex="none"
        ),
        "shield": Item.objects.create(club=club, name="Shield", ac_bonus=2),
    }


def _hero(character, club, cls):
    character.class_option = _row(club, f"Core {cls} Traits").character_class
    character.level = 1
    character.save()


def test_wizard_with_chain_mail_is_untrained(seeded, character):
    _hero(character, seeded, "Wizard")
    gear = _gear(seeded)
    assert gear["chain mail"].pk in untrained_ids(character, gear.values())


def test_fighter_is_trained(seeded, character):
    _hero(character, seeded, "Fighter")
    gear = _gear(seeded)
    assert untrained_ids(character, gear.values()) == set()


def test_wizard_with_a_fighter_level_lacks_heavy_only(seeded, character):
    _hero(character, seeded, "Wizard")
    character.level = 2
    character.save()
    CharacterAddedClass.objects.create(
        character=character,
        character_class=_row(seeded, "Core Fighter Traits").character_class,
        levels=1,
        position=1,
    )
    gear = _gear(seeded)
    assert untrained_ids(character, gear.values()) == {gear["chain mail"].pk}


def _roll_back(club):
    """Put every armor row back to the list an earlier release seeded."""
    for row in OptionFeature.objects.filter(club=club, is_srd=True, edition="2024"):
        row.effects = [e for e in row.effects if e["target"] != "armor_training"]
        row.save(update_fields=["effects"])
    for option in FeatureOption.objects.filter(feature__club=club, feature__edition="2024"):
        option.effects = [e for e in option.effects if e["target"] != "armor_training"]
        option.save(update_fields=["effects"])


def test_existing_club_is_filled_and_caught_up(seeded):
    seeded.created = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    seeded.save(update_fields=["created"])
    _roll_back(seeded)
    assert _armor(_row(seeded, "Core Fighter Traits").effects) == []
    assert "srd_armor_training_2024" in [e.key for e in missing_for(seeded)]
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert _armor(_row(seeded, "Core Fighter Traits").effects) == CORE["Fighter"]
    assert _armor(_row(seeded, "Multiclass Cleric Traits").effects) == LMS
    assert _armor(FeatureOption.objects.get(feature__club=seeded, name="Protector").effects) == [
        "heavy"
    ]
    assert "srd_armor_training_2024" not in [e.key for e in missing_for(seeded)]


def test_second_run_fills_nothing(seeded):
    _roll_back(seeded)
    first = seed_srd_features(seeded)
    assert first.filled_effects > 0
    assert seed_srd_features(seeded).filled_effects == 0


def test_edited_row_keeps_its_value(seeded):
    _roll_back(seeded)
    row = _row(seeded, "Core Fighter Traits")
    row.srd_edited = True
    row.save(update_fields=["srd_edited"])
    report = seed_srd_features(seeded)
    row.refresh_from_db()
    assert _armor(row.effects) == []
    assert any("Core Fighter Traits" in str(k) for k in report.kept_edited)
