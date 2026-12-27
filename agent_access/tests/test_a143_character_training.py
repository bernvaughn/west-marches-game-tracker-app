"""A143: agents can check training on a saved character and a preview."""

import pytest

from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature
from items.models import Item
from ledger.services import Line, record

pytestmark = [pytest.mark.django_db, pytest.mark.story("A143")]


@pytest.fixture
def read(call, gm_connection):
    def invoke(tool, **arguments):
        error, result = call(gm_connection[1], tool, **arguments)
        assert not error, result
        return result["structuredContent"]

    return invoke


def make_class(club, name, armor=(), weapons=("simple",)):
    cls = CharacterClass.objects.create(club=club, name=name)
    effects = [
        {"target": target, "key": key, "amount": "proficient"}
        for target, keys in (("weapon_training", weapons), ("armor_training", armor))
        for key in keys
    ]
    OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name=f"Core {name} Traits",
        level=1,
        effects=normalize(effects),
    )
    return cls


def sheet(read, character, cls):
    character.class_option = cls
    character.level = 1
    character.save()
    return read("get_character", character_id=character.pk)


@pytest.fixture
def gear(club, character, item):
    items = [
        item,
        Item.objects.create(club=club, name="Shield", ac_bonus=2),
        Item.objects.create(club=club, name="Chain Mail", armor_base_ac=16, armor_dex="none"),
        Item.objects.create(club=club, name="Mace", weapon_category="simple_melee"),
        Item.objects.create(club=club, name="Greatsword", weapon_category="martial_melee"),
    ]
    record(character, "award", [Line(item=i, quantity=1) for i in items])


def test_fighter_and_preview(read, club, character):
    fighter = make_class(
        club, "Fighter", ("light", "medium", "heavy", "shield"), ("simple", "martial")
    )
    build = sheet(read, character, fighter)["build"]
    preview = read("preview_character", classes=[{"class_id": fighter.pk, "level": 1}])
    for result in (build, preview):
        assert result["training_known"] is True
        assert result["armor_training"] == [
            {"key": key, "label": label, "sources": ["Core Fighter Traits"]}
            for key, label in (
                ("light", "Light armor"),
                ("medium", "Medium armor"),
                ("heavy", "Heavy armor"),
                ("shield", "Shields"),
            )
        ]
        assert result["weapon_training"] == [
            {"key": "simple", "label": "Simple weapons", "sources": ["Core Fighter Traits"]},
            {"key": "martial", "label": "Martial weapons", "sources": ["Core Fighter Traits"]},
        ]


def test_wizard_has_known_empty_armor_training(read, club, character):
    make_class(club, "Fighter", ("heavy",))
    build = sheet(read, character, make_class(club, "Wizard"))["build"]
    assert build["armor_training"] == []
    assert build["training_known"] is True


def test_unknown_training(read, character, gear):
    data = read("get_character", character_id=character.pk)
    assert data["build"]["training_known"] is False
    assert [row["trained"] for row in data["items"] if row["item_name"] != "Rope"] == [None] * 4


def test_cleric_gear(read, club, character, gear):
    cleric = make_class(club, "Cleric", ("light", "medium", "shield"))
    items = {row["item_name"]: row for row in sheet(read, character, cleric)["items"]}
    assert items["Greatsword"]["trained"] is False
    assert items["Mace"]["trained"] is True
    assert items["Chain Mail"]["trained"] is False
    assert items["Shield"]["trained"] is True
    assert "trained" not in items["Rope"]


def test_weapon_known_before_armor_catch_up(read, club, character, gear):
    data = sheet(read, character, make_class(club, "Wizard"))
    assert data["build"]["training_known"] is False
    items = {row["item_name"]: row for row in data["items"]}
    assert items["Shield"]["trained"] is None
    assert items["Greatsword"]["trained"] is False


@pytest.mark.parametrize("tool", ["get_character", "preview_character"])
def test_describe_training(describe_via_mcp, gm_connection, tool):
    error, result = describe_via_mcp(gm_connection[1], tool=tool)
    assert not error, result
    description = result["tool"]["description"]
    for field in ("armor_training", "weapon_training", "training_known"):
        assert field in description
