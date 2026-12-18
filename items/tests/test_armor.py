"""Armor data on items: the shared check, the helpers and the database checks."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from items import armor
from items.models import Item

pytestmark = pytest.mark.story("U725")


@pytest.mark.parametrize(
    ("base", "dex", "bonus", "fields"),
    [
        (None, "", None, set()),
        (14, "max2", None, set()),
        (None, "", 2, set()),
        (16, "none", -1, set()),
        (None, "full", None, {"armor_dex"}),
        (14, "", None, {"armor_dex"}),
        (0, "full", None, {"armor_base_ac"}),
        (31, "full", None, {"armor_base_ac"}),
        (None, "", 0, {"ac_bonus"}),
        (None, "", 11, {"ac_bonus"}),
        (None, "", -11, {"ac_bonus"}),
        (14, "heavy", None, {"armor_dex"}),
    ],
)
def test_armor_errors(base, dex, bonus, fields):
    assert set(armor.armor_errors(base, dex, bonus)) == fields


@pytest.mark.parametrize(
    ("text", "key"),
    [("full", "full"), ("MAX2", "max2"), ("No Dexterity (heavy)", "none"), ("", ""), (None, "")],
)
def test_parse_dex(text, key):
    assert armor.parse_dex(text) == key


def test_parse_dex_refuses_unknown():
    with pytest.raises(ValueError):
        armor.parse_dex("light")


def test_dex_value():
    assert armor.dex_value("full", 4) == 4
    assert armor.dex_value("max2", 4) == 2
    assert armor.dex_value("max2", -1) == -1
    assert armor.dex_value("none", 4) == 0
    assert armor.dex_value("none", None) == 0
    assert armor.dex_value("full", None) is None


def test_describe_and_roles():
    def item(**kw):
        return Item(name="x", **kw)

    assert armor.describe(item(armor_base_ac=14, armor_dex="max2")) == "AC 14 + Dex (max 2)"
    assert armor.describe(item(armor_base_ac=11, armor_dex="full")) == "AC 11 + Dex"
    assert armor.describe(item(armor_base_ac=16, armor_dex="none")) == "AC 16"
    assert armor.describe(item(armor_base_ac=16, armor_dex="none", ac_bonus=1)) == (
        "AC 16, +1 magic"
    )
    assert armor.describe(item(ac_bonus=2), "shield") == "Shield +2"
    assert armor.describe(item(ac_bonus=-1)) == "AC bonus −1"
    assert armor.describe(item()) == ""
    assert armor.roles_for(item(armor_base_ac=16, armor_dex="none")) == ["armor"]
    assert armor.roles_for(item(ac_bonus=2)) == ["shield", "bonus"]
    assert armor.roles_for(item()) == []


def test_clean_refuses_bad_data(club):
    with pytest.raises(ValidationError) as caught:
        Item(club=club, name="Bad", armor_dex="full").full_clean()
    assert "armor_dex" in caught.value.message_dict


@pytest.mark.django_db
@pytest.mark.parametrize(
    "kw",
    [
        {"armor_dex": "full"},
        {"armor_base_ac": 14},
        {"armor_base_ac": 31, "armor_dex": "full"},
        {"ac_bonus": 0},
        {"ac_bonus": 11},
        {"armor_base_ac": 14, "armor_dex": "heavy"},
    ],
)
def test_database_refuses_bad_data(club, kw):
    with pytest.raises(IntegrityError), transaction.atomic():
        Item.objects.create(club=club, name="Bad", **kw)


@pytest.mark.django_db
def test_new_item_has_no_armor_data(club):
    item = Item.objects.create(club=club, name="Rope")
    assert (item.armor_base_ac, item.armor_dex, item.ac_bonus) == (None, "", None)
