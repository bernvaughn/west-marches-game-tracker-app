"""Traits become club tags (U323)."""

import pytest

from items.models import Enchantment, Item, ItemTag
from items.trait_conversion import append_to_description, convert_traits, split_traits

pytestmark = pytest.mark.story("U323")


@pytest.mark.parametrize(
    ("text", "names", "extras"),
    [
        ("", [], []),
        ("Magical, Light", ["Magical", "Light"], []),
        ("magical, MAGICAL", ["magical"], []),
        ("Thrown (range 20/60)", ["Thrown"], ["range 20/60"]),
        ("Versatile (1d8, 1d10), Light", ["Versatile", "Light"], ["1d8, 1d10"]),
        ("['Weapon', 'Handaxe']", ["Weapon", "Handaxe"], []),
        ("Odd (a) (b)", ["Odd"], ["(a) (b)"]),
        ("(only brackets)", [], ["(only brackets)"]),
        ("x" * 41 + ", Ok", ["Ok"], ["x" * 41]),
        ("x" * 40, ["x" * 40], []),
    ],
)
def test_split_traits(text, names, extras):
    assert split_traits(text) == (names, extras)


def test_append_to_description():
    assert append_to_description("A", []) == "A"
    assert append_to_description("A", ["b", "c"]) == "A\n\nb\nc"
    assert append_to_description("", ["b"]) == "b"


def _run():
    out = []
    convert_traits(Item, Enchantment, ItemTag, out.append)
    return "".join(out)


def _names(item):
    return sorted(t.name for t in item.tags.all())
