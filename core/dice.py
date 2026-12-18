"""Dice formulas for ability score rolls: ``NdS``, optional ``khK``, optional ``+C`` or ``-C``.

Pure rules with no database. Examples: ``3d6``, ``4d6kh3``, ``2d6+6``, ``1d20``.
"""

import re
from dataclasses import dataclass

SIDES = (4, 6, 8, 10, 12, 20)
MAX_DICE = 10
LOW, HIGH = 1, 30
EXAMPLES = ("3d6", "4d6kh3", "2d6+6", "1d20")
_PATTERN = re.compile(r"^(\d+)d(\d+)(?:kh(\d+))?([+-]\d+)?$")


class FormulaError(ValueError):
    """A dice formula the app does not accept. The message is for a person."""


@dataclass(frozen=True)
class Formula:
    count: int
    sides: int
    keep: int
    modifier: int = 0


@dataclass(frozen=True)
class DiceRoll:
    dice: tuple
    kept: tuple
    total: int

    def as_dict(self):
        return {"dice": list(self.dice), "kept": list(self.kept), "total": self.total}


def bounds(formula):
    """Return (lowest, highest) total of a formula."""
    f = parse(formula)
    return f.keep + f.modifier, f.keep * f.sides + f.modifier


def parse(text):
    """Return a ``Formula``. Accepts a ``Formula`` too. Raises ``FormulaError``."""
    if isinstance(text, Formula):
        return text
    match = _PATTERN.match(str(text).strip().lower())
    if not match:
        raise FormulaError(
            "Write the formula like 3d6, 4d6kh3, 2d6+6 or 1d20: dice, sides, "
            "then optionally kh and a number, then optionally + or - a number."
        )
    count, sides = int(match[1]), int(match[2])
    keep = int(match[3]) if match[3] else count
    modifier = int(match[4]) if match[4] else 0
    if not 1 <= count <= MAX_DICE:
        raise FormulaError(f"Roll 1 to {MAX_DICE} dice.")
    if sides not in SIDES:
        allowed = ", ".join(str(s) for s in SIDES)
        raise FormulaError(f"Dice have {allowed} sides.")
    if match[3] and not 1 <= keep < count:
        raise FormulaError("Keep at least 1 die, and fewer than you roll.")
    result = Formula(count, sides, keep, modifier)
    low, high = keep + modifier, keep * sides + modifier
    if low < LOW or high > HIGH:
        raise FormulaError(
            f"The result must stay between {LOW} and {HIGH}. This formula gives {low} to {high}."
        )
    return result


def short(formula):
    """Return the canonical short form, for example ``4d6kh3``."""
    f = parse(formula)
    text = f"{f.count}d{f.sides}"
    if f.keep != f.count:
        text += f"kh{f.keep}"
    if f.modifier:
        text += f"{f.modifier:+d}"
    return text


def describe(formula):
    """Return the formula in words."""
    f = parse(formula)
    text = f"{f.count}d{f.sides}"
    if f.keep == f.count - 1:
        text += ", drop the lowest"
    elif f.keep != f.count:
        text += f", keep the highest {f.keep}"
    if f.modifier > 0:
        text += f" plus {f.modifier}"
    elif f.modifier < 0:
        text += f" minus {-f.modifier}"
    return text


def roll(formula, rng):
    """Roll a formula with ``rng`` (an object with ``randint``). Return a ``DiceRoll``."""
    f = parse(formula)
    dice = [rng.randint(1, f.sides) for _ in range(f.count)]
    drop = f.count - f.keep
    dropped = sorted(range(f.count), key=lambda i: (dice[i], -i))[:drop]
    kept = tuple(v for i, v in enumerate(dice) if i not in dropped)
    return DiceRoll(tuple(dice), kept, sum(kept) + f.modifier)
