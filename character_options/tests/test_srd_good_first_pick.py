"""Good first pick seeded from the SRD text."""

import pytest

from accounts.club_seeding import seed_new_club
from character_build import option_cards
from character_build.deck import build_deck
from character_options.models import CharacterClass, Feat, OptionFeature
from character_options.srd import iter_srd_modules
from character_options.srd_seed import seed_srd_features

BOONS = {
    "Barbarian": "Boon of Irresistible Offense",
    "Bard": "Boon of Spell Recall",
    "Cleric": "Boon of Fate",
    "Druid": "Boon of Dimensional Travel",
    "Fighter": "Boon of Combat Prowess",
    "Monk": "Boon of Irresistible Offense",
    "Paladin": "Boon of Truesight",
    "Ranger": "Boon of Dimensional Travel",
    "Rogue": "Boon of the Night Spirit",
    "Sorcerer": "Boon of Dimensional Travel",
    "Warlock": "Boon of Fate",
    "Wizard": "Boon of Spell Recall",
}


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


def _versatile(club):
    return OptionFeature.objects.filter(
        club=club, name="Versatile", is_srd=True, recommended_pick="Skilled"
    )


def _boon(club, cls_name):
    return OptionFeature.objects.get(
        club=club, name="Epic Boon", character_class__name=cls_name, edition="2024", is_srd=True
    )


@pytest.mark.story("U945")
def test_srd_data_names_known_boons():
    feat_names = {f.name for m in iter_srd_modules() for f in getattr(m, "FEATS", ())}
    boons = {}
    for module in iter_srd_modules():
        for cls in getattr(module, "CLASSES", ()):
            for feature in cls.features:
                if feature.name == "Epic Boon":
                    boons[cls.name] = feature
    assert {n: f.recommended_pick for n, f in boons.items() if n in BOONS} == BOONS
    for name, feature in boons.items():
        assert feature.recommended_pick in feat_names, name
    for feat in (f for m in iter_srd_modules() for f in getattr(m, "FEATS", ())):
        assert not feat.good_first_pick, feat.name


@pytest.mark.story("U945")
def test_new_club_rows_carry_the_pick(seeded):
    assert _versatile(seeded).exists()
    for name, boon in BOONS.items():
        row = _boon(seeded, name)
        assert row.recommended_pick == boon
        assert Feat.objects.filter(club=seeded, name=boon, edition="2024").exists()
    assert not Feat.objects.filter(club=seeded, good_first_pick=True).exists()


@pytest.mark.django_db
@pytest.mark.story("U945")
def test_fighter_epic_boon_card_marks_the_boon(seeded, character):
    cls = CharacterClass.objects.filter(club=seeded, name="Fighter").first()
    character.class_option = cls
    character.level = 19
    character.save()
    row = _boon(seeded, "Fighter")
    card = next(c for c in build_deck(character) if c.feature == row)
    marked = {o.name for o in option_cards.card_options(character, card) if o.good_first_pick}
    assert marked == {"Boon of Combat Prowess"}


@pytest.mark.story("U945")
def test_seeder_fills_blank_pick_on_existing_rows(seeded):
    OptionFeature.objects.filter(club=seeded).update(recommended_pick="")
    seed_srd_features(seeded)
    assert _versatile(seeded).exists()
    assert _boon(seeded, "Fighter").recommended_pick == "Boon of Combat Prowess"


@pytest.mark.story("U945")
def test_club_pick_is_kept(seeded):
    OptionFeature.objects.filter(club=seeded, name="Versatile").update(recommended_pick="Lucky")
    OptionFeature.objects.filter(
        club=seeded, name="Epic Boon", character_class__name="Fighter"
    ).update(recommended_pick="", srd_edited=True)
    seed_srd_features(seeded)
    assert OptionFeature.objects.filter(
        club=seeded, name="Versatile", recommended_pick="Lucky"
    ).exists()
    assert _boon(seeded, "Fighter").recommended_pick == ""


@pytest.mark.django_db
@pytest.mark.story("U945")
def test_human_versatile_card_marks_only_skilled(seeded, character):
    row = OptionFeature.objects.get(club=seeded, name="Versatile", is_srd=True, edition="2024")
    character.species_option = row.species
    character.level = 1
    character.save()
    card = next(c for c in build_deck(character) if c.feature == row)
    options = option_cards.card_options(character, card)
    assert {o.name for o in options if o.good_first_pick} == {"Skilled"}
    assert len(options) > 1
