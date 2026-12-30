"""Plural unit names in stacked labels and on the player stall page (U127)."""

from types import SimpleNamespace

import pytest

from items.stacked import bundle_label, plural_unit, unit_label

pytestmark = pytest.mark.story("U127")


@pytest.mark.parametrize(
    ("name", "qty", "expected"),
    [
        ("sheet", 1, "sheet"),
        ("sheet", 5, "sheets"),
        ("ft", 5, "ft"),
        ("pc", 5, "pc"),
        ("x", 5, "x"),
        ("in.", 5, "in."),
        ("ball bearing", 10, "ball bearings"),
        ("arrows", 10, "arrows"),
        ("moss", 10, "mosses"),
        ("box", 10, "boxes"),
        ("quiz", 10, "quizes"),
        ("pinch", 10, "pinches"),
        ("torch", 10, "torches"),
        ("dash", 10, "dashes"),
        ("berry", 10, "berries"),
        ("key", 10, "keys"),
    ],
)
def test_plural_unit(name, qty, expected):
    assert plural_unit(name, qty) == expected


def _stacked(unit_name="sheet", name="Parchment"):
    return SimpleNamespace(name=name, unit_name=unit_name, is_stacked=True)


def test_unit_label_one_and_many():
    assert unit_label(_stacked(), 1) == "1 sheet of Parchment"
    assert unit_label(_stacked(), 5) == "5 sheets of Parchment"
    assert unit_label(_stacked("ft", "Rope"), 40) == "40 ft of Rope"


def test_bundle_label_plural():
    assert bundle_label(_stacked(), 10) == "bundle of 10 sheets"
    assert bundle_label(_stacked(), 1) == "bundle of 1 sheet"
