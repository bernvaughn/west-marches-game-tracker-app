"""Tests for the spellcasting effect on the SRD Spellcasting and Pact Magic features."""

import datetime

import pytest

from accounts.club_seeding import seed_new_club
from accounts.models import Club, Membership
from character_options import effects
from character_options.models import CharacterClass, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.catch_up import missing_for, record_catch_up
from core.models import ClubCatchUp
from spells import casting
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U751")]

EXPECTED = {
    "Bard": ("Spellcasting", "charisma", "full_caster"),
    "Cleric": ("Spellcasting", "wisdom", "full_caster"),
    "Druid": ("Spellcasting", "wisdom", "full_caster"),
    "Sorcerer": ("Spellcasting", "charisma", "full_caster"),
    "Wizard": ("Spellcasting", "intelligence", "full_caster"),
    "Paladin": ("Spellcasting", "charisma", "half_caster"),
    "Ranger": ("Spellcasting", "wisdom", "half_caster"),
    "Warlock": ("Pact Magic", "charisma", "pact_magic"),
}


def _features(club, edition):
    found = {}
    rows = OptionFeature.objects.for_club(club).filter(
        character_class__name__in=EXPECTED, name__in=["Spellcasting", "Pact Magic"]
    )
    for row in rows:
        if row.edition == edition:
            found[row.character_class.name] = row
    return found


def _casting_effect(row):
    (effect,) = [e for e in row.effects if e["target"] == "spellcasting"]
    return effect


@pytest.mark.parametrize("edition", ["2024", "2014"])
def test_each_caster_has_its_ability_and_type(club, edition):
    seed_default_options(club)
    seed_srd_features(club)
    found = _features(club, edition)
    assert set(found) == set(EXPECTED)
    for name, (feature, ability, kind) in EXPECTED.items():
        row = found[name]
        assert row.name == feature
        effect = _casting_effect(row)
        assert (effect["key"], effect["amount"]) == (ability, kind)
        assert effects.effect_errors(row.effects, source_kind="feature") == []


def test_other_classes_have_no_spellcasting_effect(club):
    seed_default_options(club)
    seed_srd_features(club)
    rows = OptionFeature.objects.for_club(club).filter(character_class__isnull=False)
    holders = {r.character_class.name for r in rows if _has_casting(r)}
    assert holders == set(EXPECTED)


def _has_casting(row):
    return any(e["target"] == "spellcasting" for e in row.effects or [])


def test_existing_club_gets_the_effects_through_the_catch_up(club):
    Club.objects.filter(pk=club.pk).update(
        created=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    )
    club.refresh_from_db()
    seed_new_club(club)
    OptionFeature.objects.for_club(club).filter(name__in=["Spellcasting", "Pact Magic"]).update(
        effects=[]
    )
    ClubCatchUp.objects.filter(club=club, key="srd_spellcasting").delete()
    assert "srd_spellcasting" in [e.key for e in missing_for(club)]
    report = seed_srd_features(club)
    assert report.filled_effects == 16
    record_catch_up(club, "seed_srd_features")
    assert "srd_spellcasting" not in [e.key for e in missing_for(club)]
    assert _casting_effect(_features(club, "2024")["Wizard"])["key"] == "intelligence"
    assert seed_srd_features(club).filled_effects == 0


def test_an_edited_effect_list_is_kept(club):
    seed_default_options(club)
    seed_srd_features(club)
    row = _features(club, "2024")["Wizard"]
    row.effects = effects.normalize(
        [{"target": "spellcasting", "key": "wisdom", "amount": "full_caster"}]
    )
    row.save()
    seed_srd_features(club)
    row.refresh_from_db()
    assert _casting_effect(row)["key"] == "wisdom"


def test_a_seeded_wizard_gets_an_intelligence_casting_source(club, player):
    seed_default_options(club)
    seed_srd_features(club)
    wizard = CharacterClass.objects.get(club=club, name="Wizard")
    member = Membership.objects.get(user=player, club=club)
    character = factories.caster(club, member, [(wizard, 5)])
    (source,) = casting.sources(character)
    assert (source.label, source.ability, source.progression) == (
        "Wizard",
        "intelligence",
        "full_caster",
    )
