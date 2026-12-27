"""Draconic Ancestry grants the picked dragon's damage resistance."""

import io

import pytest
from django.core.management import call_command

from character_build.models import CharacterChoice
from character_build.tests.test_resistances import sheet_resistances
from character_options.models import FeatureOption, OptionFeature, Species
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core import catch_up
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1664")]

KEY = "srd_draconic_resistance"
DAMAGE = {
    "Black": "acid",
    "Blue": "lightning",
    "Brass": "fire",
    "Bronze": "lightning",
    "Copper": "acid",
    "Gold": "fire",
    "Green": "poison",
    "Red": "fire",
    "Silver": "cold",
    "White": "cold",
}


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


def ancestries(club):
    return FeatureOption.objects.filter(
        feature__club=club, feature__species__name="Dragonborn", feature__name="Draconic Ancestry"
    )


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_seeded_ancestries(seeded, edition):
    options = ancestries(seeded).filter(feature__edition=edition)
    assert sorted(options.values_list("name", flat=True)) == sorted(DAMAGE)
    for option in options:
        assert len(option.effects) == 1
        effect = option.effects[0]
        assert effect["target"] == effect["amount"] == "resistance"
        assert effect["key"] == DAMAGE[option.name]
    feature = OptionFeature.objects.get(
        club=seeded, species__name="Dragonborn", edition=edition, name="Damage Resistance"
    )
    assert feature.description and feature.effects == []


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_sheet_tracks_draconic_ancestry(seeded, character, login, player, edition):
    character.species_option = Species.objects.get(club=seeded, name="Dragonborn")
    character.rules_edition = edition
    character.save()
    client = login(player)
    assert sheet_resistances(client, character) == []

    options = ancestries(seeded).filter(feature__edition=edition)
    gold = options.get(name="Gold")
    pick = CharacterChoice.objects.create(character=character, feature=gold.feature, option=gold)
    assert sheet_resistances(client, character) == [["Fire", "Draconic Ancestry: Gold"]]
    pick.option = options.get(name="Silver")
    pick.save()
    assert sheet_resistances(client, character) == [["Cold", "Draconic Ancestry: Silver"]]


def test_catch_up_preserves_club_edits(seeded):
    options = ancestries(seeded)
    assert options.update(effects=[]) == 20
    red = options.get(feature__edition="2024", name="Red")
    red.description = "Our red dragons breathe smoke."
    red.save()
    ClubCatchUp.objects.filter(club=seeded, key=KEY).delete()
    out = io.StringIO()
    call_command("seed_srd_features", club=seeded.slug, apply=True, stdout=out)
    assert ClubCatchUp.objects.filter(club=seeded, key=KEY).exists()
    assert "kept edited option Red" in out.getvalue()
    assert list(options.filter(effects=[])) == [red]
    red.refresh_from_db()
    assert red.description == "Our red dragons breathe smoke."
    for option in options.exclude(pk=red.pk):
        assert option.effects[0]["key"] == DAMAGE[option.name]

    report = seed_srd_features(seeded)
    assert report.filled_effects == 0
    assert sum(label.endswith(" / Draconic Ancestry / Red") for label in report.kept_edited) == 1


def test_catch_up_preserves_custom_effects(seeded):
    gold = ancestries(seeded).get(feature__edition="2014", name="Gold")
    custom = [{"id": "e1", "target": "resistance", "key": "cold", "amount": "resistance"}]
    gold.effects = custom
    gold.save()
    report = seed_srd_features(seeded)
    gold.refresh_from_db()
    assert gold.effects == custom
    assert any(label.endswith(" / Draconic Ancestry / Gold") for label in report.kept_edited)


def test_catch_up_command():
    assert catch_up.entry_for_key(KEY).command == "seed_srd_features"
