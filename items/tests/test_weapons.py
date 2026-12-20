import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from items.models import Item
from items.weapons import damage_text, properties_text, property_keys, weapon_errors

pytestmark = pytest.mark.story("U835")


@pytest.mark.django_db
def test_catalogue_loads_weapon_fields(login, club, player, item):
    url = reverse("items:detail", args=[club.slug, item.pk])
    client = login(player)
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["item"].damage_dice == ""

    item.weapon_category = "martial_melee"
    item.damage_dice = "1d8"
    item.damage_type = "slashing"
    item.full_clean()
    item.save()

    response = client.get(url)
    assert response.status_code == 200
    weapon = response.context["item"]
    assert (weapon.weapon_category, weapon.damage_dice, weapon.damage_type) == (
        "martial_melee",
        "1d8",
        "slashing",
    )


@pytest.mark.parametrize(
    ("values", "field"),
    [
        ({"weapon_category": "melee"}, "weapon_category"),
        (
            {"damage_dice": "1d8", "damage_type": "slashing", "weapon_category": ""},
            "weapon_category",
        ),
        ({"damage_dice": "0d6", "damage_type": "piercing"}, "damage_dice"),
        ({"damage_dice": "1d7", "damage_type": "piercing"}, "damage_dice"),
        ({"damage_dice": "1d8\n", "damage_type": "slashing"}, "damage_dice"),
        ({"damage_dice": "1d8"}, "damage_type"),
        ({"damage_type": "slashing"}, "damage_dice"),
        ({"damage_dice": "1d8", "damage_type": "metal"}, "damage_type"),
        ({"versatile_dice": "1d10"}, "damage_dice"),
        (
            {"damage_dice": "1d8", "damage_type": "slashing", "versatile_dice": "1d3"},
            "versatile_dice",
        ),
        ({"weapon_properties": "finesse, versatile"}, "weapon_properties"),
        ({"mastery": "bash"}, "mastery"),
        ({"weapon_properties": "thrown"}, "range_normal_ft"),
        ({"weapon_properties": "ammunition", "range_normal_ft": 20}, "range_long_ft"),
        ({"weapon_properties": "thrown", "range_long_ft": 60}, "range_normal_ft"),
        (
            {"weapon_properties": "thrown", "range_normal_ft": 60, "range_long_ft": 20},
            "range_long_ft",
        ),
        ({"range_normal_ft": 20, "range_long_ft": 60}, "weapon_properties"),
    ],
)
def test_weapon_validation(values, field):
    stats = {"weapon_category": "martial_melee", **values}
    assert field in weapon_errors(**stats)
    with pytest.raises(ValidationError) as exc:
        Item(name="Weapon", **stats).full_clean(exclude=["club"], validate_constraints=False)
    assert field in exc.value.message_dict


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"weapon_category": "simple_melee", "range_normal_ft": 0}, "item_weapon_range_pair"),
        ({"weapon_category": "simple_melee", "range_long_ft": 60}, "item_weapon_range_pair"),
        (
            {"weapon_category": "simple_melee", "range_normal_ft": 60, "range_long_ft": 20},
            "item_weapon_range_pair",
        ),
        ({"damage_dice": "1d8"}, "item_weapon_needs_category"),
        ({"damage_type": "slashing"}, "item_weapon_needs_category"),
        ({"versatile_dice": "1d10"}, "item_weapon_needs_category"),
        ({"weapon_properties": "light"}, "item_weapon_needs_category"),
        ({"mastery": "sap"}, "item_weapon_needs_category"),
        ({"range_normal_ft": 0, "range_long_ft": 0}, "item_weapon_needs_category"),
    ],
)
def test_weapon_constraints(club, values, constraint):
    with pytest.raises(IntegrityError, match=constraint), transaction.atomic():
        Item.objects.create(club=club, name="Invalid weapon", **values)


@pytest.mark.parametrize(
    ("name", "stats", "properties", "damage", "mastery"),
    [
        (
            "Dagger",
            dict(
                weapon_category="simple_melee",
                damage_dice="1d4",
                damage_type="piercing",
                weapon_properties="finesse, light, thrown",
                range_normal_ft=20,
                range_long_ft=60,
            ),
            "Finesse, Light, Thrown (Range 20/60)",
            "1d4 piercing",
            "nick",
        ),
        (
            "Longsword",
            dict(
                weapon_category="martial_melee",
                damage_dice="1d8",
                damage_type="slashing",
                versatile_dice="1d10",
            ),
            "Versatile (1d10)",
            "1d8 slashing",
            "sap",
        ),
        (
            "Longbow",
            dict(
                weapon_category="martial_ranged",
                damage_dice="1d8",
                damage_type="piercing",
                weapon_properties="ammunition,heavy,two_handed",
                range_normal_ft=150,
                range_long_ft=600,
            ),
            "Ammunition (Range 150/600), Heavy, Two-Handed",
            "1d8 piercing",
            "slow",
        ),
        (
            "Blowgun",
            dict(
                weapon_category="martial_ranged",
                damage_dice="1",
                damage_type="piercing",
                weapon_properties="ammunition,loading",
                range_normal_ft=25,
                range_long_ft=100,
            ),
            "Ammunition (Range 25/100), Loading",
            "1 piercing",
            "vex",
        ),
        (
            "Net",
            dict(
                weapon_category="martial_ranged",
                weapon_properties="special,thrown",
                range_normal_ft=5,
                range_long_ft=15,
            ),
            "Special, Thrown (Range 5/15)",
            "",
            "",
        ),
    ],
)
def test_weapon_text(name, stats, properties, damage, mastery):
    item = Item(name=name, mastery=mastery, **stats)
    assert weapon_errors(**stats, mastery=mastery) == {}
    assert properties_text(item, "2014") == properties
    assert properties_text(item, "2024") == (
        f"{properties}, Mastery: {mastery.capitalize()}" if mastery else properties
    )
    assert damage_text(item) == damage


def test_property_keys():
    item = Item(weapon_properties=" finesse, light, , thrown ")
    assert property_keys(item) == ["finesse", "light", "thrown"]
    assert property_keys(Item()) == []
