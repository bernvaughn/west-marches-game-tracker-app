"""Tests for the speed effect with no heavy armor and the level table amount."""

from types import SimpleNamespace

import pytest

from character_ac.tests.factories import give, make_armor, mark, set_method
from character_ac.worn import Worn
from character_build import numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options.models import Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1560")]

TABLE = {
    "columns": ["Unarmored Movement"],
    "rows": [
        {"level": 2, "values": ["+10 ft."]},
        {"level": 6, "values": ["+15 ft."]},
        {"level": 10, "values": ["+20 ft."]},
        {"level": 14, "values": ["+25 ft."]},
        {"level": 18, "values": ["+30 ft."]},
    ],
}


def speed(character):
    return numbers.sheet_numbers(character)[("speed", "")]


def with_species(club, hero):  # noqa: F811
    hero.species_option = Species.objects.create(club=club, name="Human", speed=30)
    hero.save()
    set_method(hero, "worked")


def wear(club, hero, name, dex):  # noqa: F811
    armor = make_armor(club, name, 14, dex)
    give(hero, armor)
    mark(hero, armor, "armor")


def fast_movement(club, hero):  # noqa: F811
    with_species(club, hero)
    grant(
        club,
        hero,
        [{"target": "speed", "amount": "fixed", "value": 10, "condition": "no_heavy_armor"}],
        name="Fast Movement",
    )


def test_no_heavy_armor_counts_with_no_armor(club, hero):  # noqa: F811
    fast_movement(club, hero)
    assert speed(hero).total == 40


def test_no_heavy_armor_counts_with_medium_armor(club, hero):  # noqa: F811
    fast_movement(club, hero)
    wear(club, hero, "Half Plate", "max2")
    assert speed(hero).total == 40


def test_no_heavy_armor_does_not_count_with_heavy_armor(club, hero):  # noqa: F811
    fast_movement(club, hero)
    wear(club, hero, "Plate", "none")
    got = speed(hero)
    assert got.total == 30
    assert got.effects[0].counted is False
    assert got.effects[0].detail == "Needs no heavy armor"


def test_blank_dexterity_rule_is_not_heavy():
    assert not Worn().heavy_armor
    assert not Worn(armor_item=SimpleNamespace(armor_dex="")).heavy_armor
    assert Worn(armor_item=SimpleNamespace(armor_dex="none")).heavy_armor


@pytest.mark.parametrize(("level", "feet"), [(2, 10), (6, 15), (18, 30)])
def test_level_table_amount_reads_the_class_level(club, hero, level, feet):  # noqa: F811
    with_species(club, hero)
    grant(
        club,
        hero,
        [{"target": "speed", "amount": "level_table", "condition": "no_armor_no_shield"}],
        name="Unarmored Movement",
        level_table=TABLE,
    )
    hero.level = level
    hero.save()
    assert speed(hero).total == 30 + feet


def test_level_table_without_a_table_adds_nothing(club, hero):  # noqa: F811
    with_species(club, hero)
    grant(club, hero, [{"target": "speed", "amount": "level_table"}], name="Bare")
    assert speed(hero).total == 30
