"""Ranking utilities for stats cards (U174)."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Ranked[T]:
    """A row with its competition rank.

    Standard competition ranking (1, 1, 3): tied rows share the same rank,
    and the next rank skips the tied count.
    """

    rank: int
    row: T
    value: Any


def top_n[T](
    rows: list[T],
    key: Callable[[T], Any],
    n: int = 10,
    name: Callable[[T], str] | None = None,
    descending: bool = True,
) -> list["Ranked[T]"]:
    """Return the top ``n`` rows with competition ranks.

    Args:
        rows: Input rows to rank.
        key: Function extracting the sort value from a row.
        n: Number of top rows to return. If ``n <= 0`` or ``rows`` is empty,
            returns an empty list.
        name: Optional function extracting a name for tie-breaking.
            Defaults to ``row.name`` (attribute) or ``row["name"]`` (key).
        descending: True for highest values first (richest), False for lowest
            first (poorest).

    Returns:
        A list of ``Ranked`` objects. Ties share a rank (standard competition
        ranking). If the n-th row is tied with subsequent rows, all tied rows
        are included.
    """
    if n <= 0 or not rows:
        return []

    def _name(row: T) -> str:
        if name is not None:
            return name(row)
        if hasattr(row, "name"):
            return row.name
        if isinstance(row, dict):
            return row.get("name", "")
        return ""

    # Sort by value (descending or ascending), then case-insensitive name ascending.
    # Python's sort is stable, so sort by name first, then by value.
    sorted_rows = sorted(rows, key=lambda r: _name(r).lower())
    sorted_rows = sorted(sorted_rows, key=lambda r: key(r), reverse=descending)

    ranked: list[Ranked[T]] = []
    for i, row in enumerate(sorted_rows):
        value = key(row)
        if i == 0:
            rank = 1
        else:
            prev_value = key(sorted_rows[i - 1])
            if value == prev_value:
                rank = ranked[-1].rank
            else:
                rank = i + 1
        ranked.append(Ranked(rank=rank, row=row, value=value))

    if len(ranked) <= n:
        return ranked

    # Include all rows tied with the n-th row
    cutoff_value = ranked[n - 1].value
    result = []
    for r in ranked:
        if r.rank <= n or r.value == cutoff_value:
            result.append(r)
        else:
            break
    return result
