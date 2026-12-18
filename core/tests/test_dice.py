"""Tests for dice formulas."""

import random

import pytest

from core import dice

STORY = "U718"
pytestmark = pytest.mark.story(STORY)


@pytest.mark.parametrize(
    "text,count,sides,keep,modifier",
    [
        ("3d6", 3, 6, 3, 0),
        ("4d6kh3", 4, 6, 3, 0),
        ("2d6+6", 2, 6, 2, 6),
        ("1d20", 1, 20, 1, 0),
        (" 4D6KH3-1 ", 4, 6, 3, -1),
    ],
)
def test_valid_formulas(text, count, sides, keep, modifier):
    assert dice.parse(text) == dice.Formula(count, sides, keep, modifier)


@pytest.mark.parametrize(
    "text", ["0d6", "11d6", "1d7", "4d6kh4", "4d6kh0", "3d6+20", "1d4-5", "junk", "", "d6"]
)
def test_refused_formulas(text):
    with pytest.raises(dice.FormulaError):
        dice.parse(text)


def test_describe_in_words():
    assert dice.describe("3d6") == "3d6"
    assert dice.describe("4d6kh3") == "4d6, drop the lowest"
    assert dice.describe("5d6kh2") == "5d6, keep the highest 2"
    assert dice.describe("2d6+6") == "2d6 plus 6"
    assert dice.describe("2d10-1") == "2d10 minus 1"


def test_short_form_and_bounds():
    assert dice.short(" 4D6KH3+0 ") == "4d6kh3"
    assert dice.short("2d6+6") == "2d6+6"
    assert dice.bounds("4d6kh3") == (3, 18)
    assert dice.bounds("2d6+6") == (8, 18)
    assert dice.bounds("1d20") == (1, 20)


def test_roll_is_repeatable_and_in_bounds():
    first = dice.roll("4d6kh3", random.Random(1))
    again = dice.roll("4d6kh3", random.Random(1))
    assert first == again
    assert len(first.dice) == 4 and len(first.kept) == 3
    assert first.total == sum(first.kept)
    assert sorted(first.kept) == sorted(first.dice)[1:]
    low, high = dice.bounds("4d6kh3")
    rng = random.Random(7)
    assert all(low <= dice.roll("4d6kh3", rng).total <= high for _ in range(200))
    assert dice.roll("2d6+6", random.Random(3)).total >= 8
    assert first.as_dict()["total"] == first.total
