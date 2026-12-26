"""The 2014 SRD rows hold armor and shield training."""

import datetime

import pytest
from django.core.management import call_command

from character_build.armor_training import untrained_ids
from character_options.effects import effect_errors
from character_options.models import OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.catch_up import missing_for
from items.models import Item
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1661")]

LMS = ["light", "medium", "shield"]
LMHS = ["light", "medium", "heavy", "shield"]
CORE = {
    "Barbarian": LMS,
    "Bard": ["light"],
    "Cleric": LMS,
    "Druid": LMS,
    "Fighter": LMHS,
    "Paladin": LMHS,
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
    "Druid": LMS,
    "Fighter": LMS,
    "Paladin": LMS,
    "Ranger": LMS,
    "Rogue": ["light"],
    "Warlock": ["light"],
    "Monk": [],
    "Sorcerer": [],
    "Wizard": [],
}


def _rows(club, name, cls):
    return [
        r
        for r in OptionFeature.objects.filter(club=club, name=name, edition="2014", is_srd=True)
        if r.character_class and r.character_class.name == cls
    ]


def _row(club, name, cls):
    (row,) = _rows(club, name, cls)
    return row


def _armor(effects):
    return [e["key"] for e in effects if e["target"] == "armor_training"]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


@pytest.mark.parametrize(("cls", "keys"), CORE.items())
def test_proficiencies_hold_the_training(seeded, cls, keys):
    row = _row(seeded, "Proficiencies", cls)
    assert _armor(row.effects) == keys
    assert effect_errors(row.effects, source_kind="feature") == []


@pytest.mark.parametrize(("cls", "keys"), MULTI.items())
def test_multiclass_traits_hold_the_training(seeded, cls, keys):
    row = _row(seeded, f"Multiclass {cls} Traits", cls)
    assert _armor(row.effects) == keys
    assert effect_errors(row.effects, source_kind="feature") == []


def test_life_domain_gives_heavy(seeded):
    row = OptionFeature.objects.get(
        club=seeded, name="Bonus Proficiency", edition="2014", is_srd=True
    )
    assert _armor(row.effects) == ["heavy"]
    assert effect_errors(row.effects, source_kind="feature") == []


def _gear(club):
    return {
        "chain mail": Item.objects.create(
            club=club, name="Chain Mail", armor_base_ac=16, armor_dex="none"
        ),
        "leather": Item.objects.create(
            club=club, name="Leather", armor_base_ac=11, armor_dex="full"
        ),
        "shield": Item.objects.create(club=club, name="Shield", ac_bonus=2),
    }


def _hero(character, club, cls):
    character.class_option = _row(club, "Proficiencies", cls).character_class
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
        character_class=_row(seeded, "Multiclass Fighter Traits", "Fighter").character_class,
        levels=1,
        position=1,
    )
    gear = _gear(seeded)
    assert untrained_ids(character, gear.values()) == {gear["chain mail"].pk}


def _roll_back(club):
    """Put every 2014 armor row back to the list an earlier release seeded."""
    for row in OptionFeature.objects.filter(club=club, is_srd=True, edition="2014"):
        row.effects = [e for e in row.effects if e["target"] != "armor_training"]
        row.save(update_fields=["effects"])


def test_existing_club_is_filled_and_caught_up(seeded):
    seeded.created = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    seeded.save(update_fields=["created"])
    _roll_back(seeded)
    assert _armor(_row(seeded, "Proficiencies", "Fighter").effects) == []
    assert "srd_armor_training_2014" in [e.key for e in missing_for(seeded)]
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert _armor(_row(seeded, "Proficiencies", "Fighter").effects) == LMHS
    assert _armor(_row(seeded, "Multiclass Cleric Traits", "Cleric").effects) == LMS
    assert "srd_armor_training_2014" not in [e.key for e in missing_for(seeded)]


def test_second_run_fills_nothing(seeded):
    _roll_back(seeded)
    assert seed_srd_features(seeded).filled_effects > 0
    assert seed_srd_features(seeded).filled_effects == 0


def test_edited_row_keeps_its_value(seeded):
    _roll_back(seeded)
    row = _row(seeded, "Proficiencies", "Fighter")
    row.srd_edited = True
    row.save(update_fields=["srd_edited"])
    report = seed_srd_features(seeded)
    row.refresh_from_db()
    assert _armor(row.effects) == []
    assert any("Proficiencies" in str(k) for k in report.kept_edited)
