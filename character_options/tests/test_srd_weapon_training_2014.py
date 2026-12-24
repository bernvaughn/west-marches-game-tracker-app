"""The 2014 SRD class Proficiencies features hold weapon training effects."""

import pytest

from character_build.attacks import attack_rows
from character_options.effects import effect_errors
from character_options.models import CharacterClass, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from items.models import Item
from ledger.services import Line, record

pytestmark = [pytest.mark.django_db, pytest.mark.story("U837")]

SIMPLE = ["simple"]
MARTIAL = ["simple", "martial"]
ROGUE = ["simple", "hand_crossbow", "longsword", "rapier", "shortsword"]
CASTER = ["dagger", "dart", "sling", "quarterstaff", "light_crossbow"]
EXPECTED = {
    "Barbarian": MARTIAL,
    "Fighter": MARTIAL,
    "Paladin": MARTIAL,
    "Ranger": MARTIAL,
    "Cleric": SIMPLE,
    "Warlock": SIMPLE,
    "Monk": ["simple", "shortsword"],
    "Bard": ROGUE,
    "Rogue": ROGUE,
    "Sorcerer": CASTER,
    "Wizard": CASTER,
    "Druid": ["simple", "scimitar"],
}


def _row(club, cls):
    return OptionFeature.objects.get(
        club=club, character_class__name=cls, name="Proficiencies", edition="2014", is_srd=True
    )


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


@pytest.mark.parametrize(("cls", "keys"), list(EXPECTED.items()))
def test_seeded_row_holds_the_effects(seeded, cls, keys):
    row = _row(seeded, cls)
    assert [e["key"] for e in row.effects] == keys
    assert all(e["target"] == "weapon_training" for e in row.effects)
    assert effect_errors(row.effects, source_kind="feature") == []


def _hero(club, character, cls):
    character.level = 1
    character.strength = 14
    character.rules_edition = "2014"
    character.class_option = CharacterClass.objects.get(club=club, name=cls)
    character.save()


def test_wizard_trains_dagger_and_quarterstaff_only(seeded, character):
    _hero(seeded, character, "Wizard")
    for name, cat in (("Dagger", "simple_melee"), ("Quarterstaff", "simple_melee")):
        item = Item.objects.create(
            club=seeded, name=name, weapon_category=cat, damage_dice="1d6", damage_type="piercing"
        )
        record(character, "award", [Line(item=item, quantity=1)])
    for name, cat in (("Club", "simple_melee"), ("Longsword", "martial_melee")):
        item = Item.objects.create(
            club=seeded, name=name, weapon_category=cat, damage_dice="1d8", damage_type="slashing"
        )
        record(character, "award", [Line(item=item, quantity=1)])
    rows = {r.name: r.working for r in attack_rows(character)}
    assert rows["Dagger"] == "Strength +2, proficiency +2"
    assert rows["Quarterstaff"] == "Strength +2, proficiency +2"
    assert rows["Club"] == "Strength +2, not proficient"
    assert rows["Longsword"] == "Strength +2, not proficient"


def test_rogue_trains_rapier_not_greatsword(seeded, character):
    _hero(seeded, character, "Rogue")
    for name, cat in (("Rapier", "martial_melee"), ("Greatsword", "martial_melee")):
        item = Item.objects.create(
            club=seeded, name=name, weapon_category=cat, damage_dice="1d8", damage_type="piercing"
        )
        record(character, "award", [Line(item=item, quantity=1)])
    rows = {r.name: r.working for r in attack_rows(character)}
    assert rows["Rapier"] == "Strength +2, proficiency +2"
    assert rows["Greatsword"] == "Strength +2, not proficient"


def test_blank_row_is_filled_again(seeded):
    row = _row(seeded, "Wizard")
    row.effects = []
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert [e["key"] for e in row.effects] == CASTER


def test_edited_row_keeps_its_value(seeded):
    row = _row(seeded, "Wizard")
    row.effects = []
    row.srd_edited = True
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects == []
