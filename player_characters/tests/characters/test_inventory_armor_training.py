import pytest
from django.urls import reverse

from character_ac.tests.factories import mark
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import Feat, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from items.models import Item
from ledger.services import Line, record
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.story("U1760"), pytest.mark.django_db]

TAG = "Not trained"


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


def _class(club, name):
    row = OptionFeature.objects.get(club=club, name=f"Core {name} Traits", edition="2024")
    return row.character_class


def _gear(club, character):
    gear = {
        "chain mail": Item.objects.create(
            club=club, name="Chain Mail", armor_base_ac=16, armor_dex="none"
        ),
        "scale mail": Item.objects.create(
            club=club, name="Scale Mail", armor_base_ac=14, armor_dex="max2"
        ),
        "shield": Item.objects.create(club=club, name="Shield", ac_bonus=2),
    }
    for item in gear.values():
        record(character, "award", [Line(item=item, quantity=1)])
    return gear


def _rows(resp):
    return {r["item"].name: r for g in resp.context["inventory_groups"] for r in g["rows"]}


def _page(login, player, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url, {"tab": "inventory"})


def _hero(character, club, cls):
    character.class_option = _class(club, cls)
    character.level = 1
    character.save()


def _tagged(resp):
    return {name for name, r in _rows(resp).items() if r["armor_not_trained"]}


def test_wizard_sees_the_tag_on_chain_mail_and_fighter_does_not(seeded, login, player, character):
    _hero(character, seeded, "Wizard")
    _gear(seeded, character)
    resp = _page(login, player, seeded, character)
    assert TAG in resp.content.decode()
    assert "The sheet numbers do not change" in resp.content.decode()
    assert _tagged(resp) == {"Chain Mail", "Scale Mail", "Shield"}
    _hero(character, seeded, "Fighter")
    resp = _page(login, player, seeded, character)
    assert TAG not in resp.content.decode()


def test_armored_feat_clears_medium_and_shield_only(seeded, login, player, character):
    _hero(character, seeded, "Wizard")
    _gear(seeded, character)
    slot = OptionFeature.objects.create(
        club=seeded,
        character_class=character.class_option,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    feat = Feat.objects.create(
        club=seeded,
        name="Moderately Armored",
        effects=normalize(
            [
                {"target": "armor_training", "key": "medium", "amount": "proficient"},
                {"target": "armor_training", "key": "shield", "amount": "proficient"},
            ]
        ),
    )
    CharacterChoice.objects.create(character=character, feature=slot, slot=0, feat=feat)
    resp = _page(login, player, seeded, character)
    assert _tagged(resp) == {"Chain Mail"}


def test_added_fighter_level_leaves_only_heavy(seeded, login, player, character):
    _hero(character, seeded, "Wizard")
    character.level = 2
    character.save()
    CharacterAddedClass.objects.create(
        character=character,
        character_class=_class(seeded, "Fighter"),
        levels=1,
        position=1,
    )
    _gear(seeded, character)
    resp = _page(login, player, seeded, character)
    assert _tagged(resp) == {"Chain Mail"}


def test_worn_untrained_armor_is_tagged(seeded, login, player, character):
    _hero(character, seeded, "Wizard")
    gear = _gear(seeded, character)
    mark(character, gear["chain mail"], "armor")
    resp = _page(login, player, seeded, character)
    row = _rows(resp)["Chain Mail"]
    assert row["worn"]
    assert row["armor_not_trained"]
    assert TAG in resp.content.decode()


def test_club_without_training_rows_shows_no_tag(club, login, player, character):
    _gear(club, character)
    resp = _page(login, player, club, character)
    assert TAG not in resp.content.decode()
