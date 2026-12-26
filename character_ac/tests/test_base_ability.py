import pytest

from character_ac import ac
from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build import numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U1641"),
    pytest.mark.story("U1642"),
    pytest.mark.story("U1643"),
]


def draconic(club, hero):  # noqa: F811
    hero.dexterity, hero.constitution = 14, 14
    hero.save()
    grant(
        club,
        hero,
        [
            {
                "target": "ac_base",
                "amount": "base_ability",
                "value": 12,
                "ability": "constitution",
                "condition": "light_or_no_armor_no_shield",
            }
        ],
        name="Scales",
    )
    set_method(hero, "worked")
    return hero


def total(character):
    return numbers.sheet_numbers(character)[("ac", "")]


def notes(character):
    return {c.label: (c.used, c.note) for c in ac.candidates(character)}


def test_no_armor(club, hero):  # noqa: F811
    got = total(draconic(club, hero))
    assert (got.total, got.base.label, got.base.detail) == (14, "Scales", "12 + 2 Con")


def test_light_armor(club, hero):  # noqa: F811
    draconic(club, hero)
    leather = make_armor(club, "Leather", 11, "full")
    give(hero, leather)
    mark(hero, leather, "armor")
    assert notes(hero)["Scales"] == (True, "")
    assert total(hero).total == 14


def test_medium_armor_blocks(club, hero):  # noqa: F811
    draconic(club, hero)
    hide = make_armor(club, "Half Plate", 15, "max2")
    give(hero, hide)
    mark(hero, hide, "armor")
    assert notes(hero)["Scales"] == (False, "Needs light or no armor and no shield")


def test_shield_blocks(club, hero):  # noqa: F811
    draconic(club, hero)
    shield = make_shield(club, "Shield", 2)
    give(hero, shield)
    mark(hero, shield, "shield")
    assert notes(hero)["Scales"] == (False, "Needs light or no armor and no shield")
