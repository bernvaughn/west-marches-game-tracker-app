"""Edition tags of Half-Elf, Half-Orc, Goliath and Aasimar."""

import importlib

import pytest

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from character_build import build
from character_build.models import CharacterChoice
from character_options.defaults import SPECIES_EDITIONS
from character_options.models import OptionFeature, Species
from character_options.services import active_options, seed_default_options
from character_options.srd import edition2014_species_backgrounds_feats as data2014
from character_options.srd import species_backgrounds_feats as data2024
from character_options.srd_seed import seed_srd_features
from player_characters.models import Character

_m = importlib.import_module("character_options.migrations.0009_species_edition_tags")
ASI = _m.ASI
ASI_TEXTS = _m.ASI_TEXTS
GOLIATH_FEATURES = _m.GOLIATH_FEATURES
restore_species_editions = _m.restore_species_editions
retag_species_editions = _m.retag_species_editions

pytestmark = [pytest.mark.django_db, pytest.mark.story("U518")]


def _feature(club, species, name):
    return OptionFeature.objects.for_club(club).filter(species__name=species, name=name)


def _club(name, edition):
    club = Club.objects.create(name=name, rules_edition=edition)
    seed_new_club(club)
    return club


def _hero(club, owner, species_name):
    species = Species.objects.for_club(club).get(name=species_name)
    return Character.objects.create(
        club=club, owner=owner, name=f"{species_name} hero", species_option=species
    )


def _names(character):
    return {r.name for r in build.load_build(character).features}


def test_seed_data_shape():
    for species in data2014.SPECIES:
        if species.name in ("Half-Elf", "Half-Orc"):
            asi = next(f for f in species.features if f.name == ASI)
            assert asi.edition == "2014"
            others = [f for f in species.features if f.name != ASI]
            assert all(f.edition is None for f in others)
    goliath = next(s for s in data2024.SPECIES if s.name == "Goliath")
    assert goliath.edition == ""
    assert {f.name: f.edition for f in goliath.features} == dict.fromkeys(GOLIATH_FEATURES, "2024")
    assert "Aasimar" not in SPECIES_EDITIONS
    assert SPECIES_EDITIONS["Orc"] == "2024"


def test_new_club_rows():
    club = _club("New", "2024")
    for species in ("Half-Elf", "Half-Orc"):
        assert Species.objects.for_club(club).get(name=species).edition == ""
        assert _feature(club, species, ASI).get().edition == "2014"
        assert _feature(club, species, "Darkvision").get().edition == ""
    for name in GOLIATH_FEATURES:
        assert _feature(club, "Goliath", name).get().edition == "2024"
    assert Species.objects.for_club(club).get(name="Goliath").edition == ""
    assert Species.objects.for_club(club).get(name="Aasimar").edition == ""
    assert Species.objects.for_club(club).get(name="Orc").edition == "2024"


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_pickers_and_sheets(edition, player):
    from accounts.models import Membership

    club = _club(f"Club {edition}", edition)
    owner = Membership.objects.get_or_create(user=player, club=club)[0]
    names = set(active_options(club, Species, edition).values_list("name", flat=True))
    assert {"Half-Elf", "Half-Orc", "Goliath", "Aasimar"} <= names
    assert ("Orc" in names) == (edition == "2024")
    for species in ("Half-Elf", "Half-Orc"):
        hero = _hero(club, owner, species)
        assert hero.rules_edition == edition
        assert (ASI in _names(hero)) == (edition == "2014")
        assert "Darkvision" in _names(hero)
    goliath = _hero(club, owner, "Goliath")
    pending = {s.feature.name for s in build.pending_choices(goliath)}
    if edition == "2024":
        assert set(GOLIATH_FEATURES) - {"Large Form"} <= _names(goliath)
        assert "Giant Ancestry" in pending
    else:
        assert not set(GOLIATH_FEATURES) & _names(goliath)
        assert "Giant Ancestry" not in pending
    assert not _names(_hero(club, owner, "Aasimar")) & set(GOLIATH_FEATURES)


def test_pick_is_kept_through_migration(player):
    from accounts.models import Membership

    club = _club("Pick", "2024")
    owner = Membership.objects.get_or_create(user=player, club=club)[0]
    restore_species_editions(Species, OptionFeature)
    hero = _hero(club, owner, "Goliath")
    slot = _feature(club, "Goliath", "Giant Ancestry").get()
    option = slot.options.get(name="Fire's Burn")
    CharacterChoice.objects.create(character=hero, feature=slot, option=option)
    retag_species_editions(Species, OptionFeature)
    state = build.load_build(hero)
    assert {p.option_id for p in state.picks.values()} == {option.pk}
    assert "Giant Ancestry" not in {s.feature.name for s in build.pending_choices(hero)}
    Character.objects.filter(pk=hero.pk).update(rules_edition="2014")
    assert "Giant Ancestry" not in _names(Character.objects.get(pk=hero.pk))
    assert CharacterChoice.objects.filter(character=hero, option=option).exists()
    Character.objects.filter(pk=hero.pk).update(rules_edition="2024")
    assert "Giant Ancestry" in _names(Character.objects.get(pk=hero.pk))


def test_migration_retags_and_reverses():
    club = _club("Mig", "2024")
    restore_species_editions(Species, OptionFeature)
    aasimar = Species.objects.for_club(club).get(name="Aasimar")
    assert aasimar.edition == "2024"
    assert _feature(club, "Half-Elf", ASI).get().edition == ""
    retag_species_editions(Species, OptionFeature)
    aasimar.refresh_from_db()
    assert aasimar.edition == ""
    assert _feature(club, "Half-Orc", ASI).get().edition == "2014"
    assert _feature(club, "Goliath", "Large Form").get().edition == "2024"
    assert _feature(club, "Half-Orc", "Darkvision").get().edition == ""
    restore_species_editions(Species, OptionFeature)
    aasimar.refresh_from_db()
    assert aasimar.edition == "2024"
    assert _feature(club, "Half-Orc", ASI).get().edition == ""
    assert _feature(club, "Goliath", "Large Form").get().edition == ""


def test_migration_keeps_admin_edits():
    club = _club("Edit", "2024")
    restore_species_editions(Species, OptionFeature)
    asi = _feature(club, "Half-Elf", ASI).get()
    asi.description = "Custom text."
    asi.save()
    ancestry = _feature(club, "Goliath", "Giant Ancestry").get()
    ancestry.level = 3
    ancestry.save()
    own = Species.objects.for_club(club).get(name="Aasimar")
    own.edition = ""
    own.save()
    retag_species_editions(Species, OptionFeature)
    asi.refresh_from_db()
    ancestry.refresh_from_db()
    assert asi.edition == ""
    assert ancestry.edition == ""
    assert _feature(club, "Half-Orc", ASI).get().edition == "2014"
    assert Species.objects.for_club(club).get(name="Aasimar").edition == ""


def test_migration_skips_a_clash():
    club = _club("Clash", "2024")
    restore_species_editions(Species, OptionFeature)
    species = Species.objects.for_club(club).get(name="Half-Elf")
    OptionFeature.objects.create(
        club=club, species=species, name=ASI, edition="2014", description="Mine"
    )
    retag_species_editions(Species, OptionFeature)
    editions = sorted(_feature(club, "Half-Elf", ASI).values_list("edition", flat=True))
    assert editions == ["", "2014"]


def _count(club):
    return OptionFeature.objects.for_club(club).count(), Species.objects.for_club(club).count()


def test_seed_rerun_changes_nothing():
    club = _club("Rerun", "2024")
    before = _count(club)
    for _ in range(2):
        seed_default_options(club)
        seed_srd_features(club)
    assert _count(club) == before
    assert _feature(club, "Half-Elf", ASI).get().edition == "2014"
    assert _feature(club, "Goliath", "Giant Ancestry").get().edition == "2024"
    # After the migration on an old club
    restore_species_editions(Species, OptionFeature)
    retag_species_editions(Species, OptionFeature)
    seed_srd_features(club)
    assert _count(club) == before
    assert _feature(club, "Half-Elf", ASI).get().edition == "2014"
    assert Species.objects.for_club(club).get(name="Aasimar").edition == ""


def test_seed_rerun_with_admin_edited_asi():
    club = _club("Edited", "2024")
    asi = _feature(club, "Half-Orc", ASI).get()
    asi.edition = ""
    asi.save()
    seed_srd_features(club)
    assert _feature(club, "Half-Orc", ASI).get().edition == ""
    assert ASI_TEXTS
