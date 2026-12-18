"""When a stats board has enough data to show (U637).

A board shows only when it has at least ``MIN_ROWS`` values and the values are not all
equal. Otherwise the card keeps its title and shows one waiting line in place of its rows.
A new board adds one row to ``WAITING``. A board that is not in ``WAITING`` always shows.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

MIN_ROWS = 3


def enough_data(values: list, min_rows: int = MIN_ROWS) -> bool:
    """Return True when there are ``min_rows`` values and they are not all equal."""
    return len(values) >= min_rows and len(set(values)) > 1


def ranks(data: dict[str, Any]) -> list[int]:
    """Ranks of a ranked board. All ranks are 1 exactly when all values tie."""
    return [row["rank"] for row in data.get("rows", [])]


def character_levels(data: dict[str, Any]) -> list[int]:
    """One level per character, from rows that hold a level and a character count."""
    return [row["level"] for row in data.get("rows", []) for _ in range(row["count"])]


@dataclass(frozen=True, slots=True)
class Waiting:
    """How to test one board and what to say while it waits."""

    values: Callable[[dict[str, Any]], list]
    text: str


WAITING: dict[str, Waiting] = {
    "coins_richest": Waiting(
        ranks,
        "Ranks characters by coins. Shows when three characters have coins and the amounts differ.",
    ),
    "coins_poorest": Waiting(
        ranks,
        "Ranks characters with the fewest coins. Shows when the club has three"
        " characters and their coins differ.",
    ),
    "item_value": Waiting(
        ranks,
        "Ranks characters by the value of their items. Shows when three characters"
        " hold items and the values differ.",
    ),
    "hoard": Waiting(
        ranks,
        "Ranks characters by how many different items they hold. Shows when three"
        " characters hold items and the counts differ.",
    ),
    "junk_for_sale": Waiting(
        ranks,
        "Ranks open shops by the value of their junk. Shows when three shops list"
        " junk and the totals differ.",
    ),
    "species": Waiting(
        ranks,
        "Counts the characters of each species. Shows when the club has three"
        " species and one is more common.",
    ),
    "class": Waiting(
        ranks,
        "Counts the characters in each class. Shows when the club has three"
        " classes and one is more common.",
    ),
    "pair": Waiting(
        ranks,
        "Counts each species and class pair. Shows when the club has three pairs"
        " and one is more common.",
    ),
    "levels": Waiting(
        character_levels,
        "Counts the characters at each level. Shows when three characters have a"
        " level and they are not all at the same level.",
    ),
    "wealth_by_level": Waiting(
        character_levels,
        "Compares average wealth at each level. Shows when two levels each have"
        " two or more characters.",
    ),
}


def waiting_text(key: str, data: dict[str, Any]) -> str | None:
    """Return the waiting line for a board that lacks data, else None."""
    rule = WAITING.get(key)
    if rule is None or enough_data(rule.values(data)):
        return None
    return rule.text
