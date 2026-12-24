"""The seeded SRD Archery feat and fighting style options add +2 to ranged attack rows."""

import pytest

from character_build.attacks import attack_rows
from character_build.models import CharacterChoice
from character_build.tests.test_attacks import _weapon, give, longsword
from character_options.models import Feat, FeatureOption, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.story("U837"), pytest.mark.django_db]

ARCHERY = [{"target": "attack", "key": "ranged", "amount": "fixed", "value": 2}]


@pytest.fixture
def hero(character):
    character.level = 1
    character.strength = 16
    character.dexterity = 10
    character.save()
    return character


def _effect(rows):
    return [{k: e[k] for k in ("target", "key", "amount", "value")} for e in rows.effects]


def _fighter(club, hero, edition):
    feature = OptionFeature.objects.for_club(club).get(
        character_class__name="Fighter", name="Fighting Style", edition=edition
    )
    hero.dexterity = 16
    hero.level = 3
    hero.rules_edition = edition
    hero.class_option = feature.character_class
    hero.save()
    give(hero, _weapon(club, "Longbow", "martial_ranged", "ammunition"))
    give(hero, longsword(club))
    return feature


def _bonuses(hero):
    return {row.name: row.bonus for row in attack_rows(hero)}


def test_2024_archery_feat(club, hero):
    seed_default_options(club)
    seed_srd_features(club)
    feature = _fighter(club, hero, "2024")
    feat = Feat.objects.for_club(club).get(name="Archery", edition="2024")
    CharacterChoice.objects.create(character=hero, feature=feature, slot=0, feat=feat)
    assert _bonuses(hero) == {"Longbow": 3 + 2 + 2, "Longsword": 5}


@pytest.mark.parametrize("class_name", ["Fighter", "Ranger"])
def test_2014_archery_option_is_seeded(club, class_name):
    seed_default_options(club)
    seed_srd_features(club)
    option = FeatureOption.objects.get(
        feature__club=club,
        feature__character_class__name=class_name,
        feature__edition="2014",
        feature__name="Fighting Style",
        name="Archery",
    )
    assert _effect(option) == ARCHERY


def test_2014_archery_option(club, hero):
    seed_default_options(club)
    seed_srd_features(club)
    feature = _fighter(club, hero, "2014")
    option = FeatureOption.objects.get(feature=feature, name="Archery")
    CharacterChoice.objects.create(character=hero, feature=feature, slot=0, option=option)
    assert _bonuses(hero) == {"Longbow": 3 + 2 + 2, "Longsword": 5}


def test_existing_club_is_filled_but_edits_stay(club):
    seed_default_options(club)
    seed_srd_features(club)
    feat = Feat.objects.for_club(club).get(name="Archery", edition="2024")
    fighter = FeatureOption.objects.get(
        feature__club=club,
        feature__character_class__name="Fighter",
        feature__edition="2014",
        name="Archery",
    )
    ranger = FeatureOption.objects.get(
        feature__club=club,
        feature__character_class__name="Ranger",
        feature__edition="2014",
        name="Archery",
    )
    for row in (feat, fighter, ranger):
        row.effects = []
        row.save()
    own = [{"target": "ac", "amount": "fixed", "value": 1}]
    ranger.effects = own
    ranger.save()
    report = seed_srd_features(club)
    feat.refresh_from_db()
    fighter.refresh_from_db()
    ranger.refresh_from_db()
    assert _effect(feat) == ARCHERY
    assert _effect(fighter) == ARCHERY
    assert ranger.effects == own
    assert report.filled_effects >= 2
