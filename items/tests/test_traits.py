"""Tests for trait parsing, form saving and the printed-list migration (U322)."""

import pytest

from items.traits import PALETTE_KEYS, default_color, parse_traits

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


def test_default_color_is_stable_and_ignores_case():
    assert default_color("Magical") == default_color("magical")
    assert default_color("Magical") in PALETTE_KEYS
    assert default_color("Light") == default_color("Light")
