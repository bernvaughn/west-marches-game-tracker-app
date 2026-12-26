import pytest

from character_build.armor_training import training_keys, untrained_ids
from character_build.build import load_build
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, Feat, OptionFeature, Species
from items import armor
from items.models import Item

pytestmark = [pytest.mark.story("U1661"), pytest.mark.django_db]

WEAPON = {"target": "weapon_training", "key": "simple", "amount": "proficient"}


def item(club, name, **fields):
    return Item.objects.create(club=club, name=name, **fields)


def gear(club):
    return {
        "leather": item(club, "Leather", armor_base_ac=11, armor_dex="full"),
        "chain shirt": item(club, "Chain Shirt", armor_base_ac=13, armor_dex="max2"),
        "chain mail": item(club, "Chain Mail", armor_base_ac=16, armor_dex="none"),
        "shield": item(club, "Shield", ac_bonus=2),
        "rope": item(club, "Rope"),
        "ring": item(club, "Ring of Warding", ac_bonus=1),
    }


def test_category(club):
    g = gear(club)
    got = {name: armor.category(i) for name, i in g.items()}
    assert got == {
        "leather": "light",
        "chain shirt": "medium",
        "chain mail": "heavy",
        "shield": "shield",
        "rope": "",
        "ring": "",
    }


def make_class(club, character, extra=()):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Training",
        level=1,
        effects=normalize([WEAPON, *extra]),
    )
    character.class_option = cls
    character.save()
    return cls


def medium_training(club):
    return [{"target": "armor_training", "key": "medium", "amount": "proficient"}]


def test_marks_chain_mail_without_armor_training(club, character):
    make_class(club, character)
    OptionFeature.objects.create(
        club=club,
        species=Species.objects.create(club=club, name="Elf"),
        name="Other",
        level=1,
        effects=normalize(medium_training(club)),
    )
    g = gear(club)
    marked = untrained_ids(character, g.values())
    assert marked == {g["leather"].pk, g["chain shirt"].pk, g["chain mail"].pk, g["shield"].pk}


def test_class_training_removes_the_mark(club, character):
    make_class(club, character, medium_training(club))
    g = gear(club)
    marked = untrained_ids(character, g.values())
    assert g["chain shirt"].pk not in marked
    assert g["chain mail"].pk in marked
    assert training_keys(character, load_build(character)) == {"medium"}


def test_a_feat_removes_the_mark_on_medium_and_shields(club, character):
    cls = make_class(club, character)
    slot = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    feat = Feat.objects.create(
        club=club,
        name="Moderately Armored",
        effects=normalize(
            [
                {"target": "armor_training", "key": "medium", "amount": "proficient"},
                {"target": "armor_training", "key": "shield", "amount": "proficient"},
            ]
        ),
    )
    CharacterChoice.objects.create(character=character, feature=slot, slot=0, feat=feat)
    OptionFeature.objects.create(
        club=club,
        species=Species.objects.create(club=club, name="Elf"),
        name="Armor Training",
        level=1,
        effects=normalize([{"target": "armor_training", "key": "light", "amount": "proficient"}]),
    )
    g = gear(club)
    assert untrained_ids(character, g.values()) == {g["leather"].pk, g["chain mail"].pk}


def test_marks_nothing_when_the_club_has_no_armor_training_rows(club, character):
    make_class(club, character)
    assert untrained_ids(character, gear(club).values()) == set()


def test_marks_nothing_without_class_weapon_training(club, character):
    cls = CharacterClass.objects.create(club=club, name="Plain")
    OptionFeature.objects.create(
        club=club, character_class=cls, name="X", level=1, effects=normalize(medium_training(club))
    )
    character.class_option = cls
    character.save()
    assert untrained_ids(character, gear(club).values()) == set()


@pytest.mark.story("U1760")
def test_untrained_note_by_edition():
    from character_build.armor_training import untrained_note

    assert "Disadvantage on D20 Tests" in untrained_note("heavy", "2024")
    assert "no AC from this shield" in untrained_note("shield", "2024")
    assert "disadvantage on ability checks" in untrained_note("shield", "2014")
    assert "sheet numbers do not change" in untrained_note("heavy", "2014")
