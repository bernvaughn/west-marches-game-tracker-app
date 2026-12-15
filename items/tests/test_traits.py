"""Tests for trait parsing, form saving and the printed-list migration (U322)."""

import importlib
from types import SimpleNamespace

import pytest
from django.apps import apps

from items.models import Enchantment, Item
from items.traits import PALETTE_KEYS, default_color, normalize_traits, parse_traits

pytestmark = pytest.mark.story("U322")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ("", []),
        ("   ", []),
        ("Magical, Light", ["Magical", "Light"]),
        ("Magical,, ,Light,", ["Magical", "Light"]),
        ("['Weapon', 'Handaxe']", ["Weapon", "Handaxe"]),
        ('["Weapon", "Handaxe"]', ["Weapon", "Handaxe"]),
        ("[Weapon, Handaxe]", ["Weapon", "Handaxe"]),
        ("Magical\n\n['Weapon', 'Light']", ["Magical", "Weapon", "Light"]),
        ("Magical, Light\n\nlight, MAGICAL, Fire", ["Magical", "Light", "Fire"]),
        ("'Fire', \"Cold\"", ["Fire", "Cold"]),
        (["Weapon", " Handaxe ", "weapon", ""], ["Weapon", "Handaxe"]),
        (("a", "b"), ["a", "b"]),
    ],
)
def test_parse_traits(value, expected):
    assert parse_traits(value) == expected


def test_normalize_traits_joins_with_comma():
    assert normalize_traits("['Weapon', 'Handaxe']") == "Weapon, Handaxe"
    assert normalize_traits(["a", "b"]) == "a, b"
    assert normalize_traits(None) == ""


def test_default_color_is_stable_and_ignores_case():
    assert default_color("Magical") == default_color("magical")
    assert default_color("Magical") in PALETTE_KEYS
    assert default_color("Light") == default_color("Light")


@pytest.mark.django_db
def test_migration_fixes_printed_lists_only(club):
    migration = importlib.import_module("items.migrations.0019_fix_printed_traits")
    printed = Item.objects.create(club=club, name="Axe", traits="['Weapon', 'Handaxe']")
    plain = Item.objects.create(club=club, name="Rope", traits="Light,  Cord")
    empty = Item.objects.create(club=club, name="Stone")
    ench = Enchantment.objects.create(club=club, name_pattern="{base} of Wind", traits="['Wind']")
    other = Enchantment.objects.create(club=club, name_pattern="{base} of Fire", traits="Fire")
    generated = Item.objects.create(
        club=club,
        name="Axe of Wind",
        base_item=printed,
        enchantment=ench,
        traits=f"{printed.traits}\n\n{ench.traits}",
    )

    migration.fix_printed_traits(apps, SimpleNamespace())

    for obj in (printed, plain, empty, ench, other, generated):
        obj.refresh_from_db()
    assert printed.traits == "Weapon, Handaxe"
    assert plain.traits == "Light,  Cord"
    assert empty.traits == ""
    assert ench.traits == "Wind"
    assert other.traits == "Fire"
    assert generated.traits == "Weapon, Handaxe\n\nWind"
