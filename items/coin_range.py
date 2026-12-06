"""Shared coin range helpers for coin bags.

Pure functions with no database access.  All amounts are in copper pieces.
"""

from __future__ import annotations

import random
from typing import Any

from django.core.exceptions import ValidationError

from ledger.coins import format_coins


def validate_coin_range(min: int | None, max: int | None, step: int | None) -> None:
    """Validate a coin range (min, max, optional step) in copper.

    Raises :class:`~django.core.exceptions.ValidationError` keyed by model
    field name so forms and MCP can reuse the dict as-is.

    Rules in order:
      - step with no range: error on coins_round_cp
      - only one end set: error on the missing end
      - negative values: error on that field
      - max < 1: error on coins_max_cp
      - max < min: error on coins_max_cp
      - step < 1: error on coins_round_cp
      - no multiple of step in [min, max]: error on coins_round_cp
    """

    errors: dict[str, list[str]] = {}

    # Step with no range.
    if step is not None and (min is None or max is None):
        errors.setdefault("coins_round_cp", []).append(
            "A round-to step needs both a min and a max coin amount."
        )

    # Only one end set.
    if min is None and max is not None:
        errors.setdefault("coins_min_cp", []).append(
            "A coin range needs both a min and a max amount."
        )
    elif min is not None and max is None:
        errors.setdefault("coins_max_cp", []).append(
            "A coin range needs both a min and a max amount."
        )

    # Negative values (only when both ends are set).
    if min is not None and max is not None:
        if min < 0:
            errors.setdefault("coins_min_cp", []).append(
                "The minimum coin amount cannot be negative."
            )
        if max < 0:
            errors.setdefault("coins_max_cp", []).append(
                "The maximum coin amount cannot be negative."
            )
        if max < 1:
            errors.setdefault("coins_max_cp", []).append(
                "The maximum coin amount must be at least 1."
            )
        if max < min:
            errors.setdefault("coins_max_cp", []).append(
                "The maximum coin amount must be at least the minimum."
            )

    # Step < 1 (only when step is set).
    if step is not None and step < 1:
        errors.setdefault("coins_round_cp", []).append("The round-to step must be at least 1.")

    # No multiple of step in [min, max] (only when all three are set and step >= 1).
    if min is not None and max is not None and step is not None and step >= 1:
        first = -(-min // step) * step
        last = (max // step) * step
        if first > last:
            errors.setdefault("coins_round_cp", []).append(
                "The round-to step has no multiple inside the coin range."
            )

    if errors:
        raise ValidationError(errors)


def coin_candidates(
    min: int | None, max: int | None, step: int | None
) -> tuple[int | None, int | None, int]:
    """Return ``(first, last, count)`` of candidate amounts in ``[min, max]``.

    With no step: ``(min, max, max - min + 1)``.
    With a step: ``first = ceil(min/S)*S``, ``last = floor(max/S)*S``,
    ``count = (last - first)//S + 1``, or ``count = 0`` with
    ``first = last = None`` when none fit.  Uses integer maths only.
    """

    if step is None:
        return (min, max, max - min + 1)

    first = -(-min // step) * step
    last = (max // step) * step
    if first > last:
        return (None, None, 0)
    count = (last - first) // step + 1
    return (first, last, count)


def roll_coins(min: int, max: int, step: int | None, rng: random.Random) -> int:
    """Roll one coin amount within ``[min, max]`` with an optional step.

    ``rng`` is required.  Draws nothing when the amount is fixed
    (min == max with no step, or exactly one candidate with a step).
    Raises :class:`ValueError` when there are no candidates.
    """

    first, last, count = coin_candidates(min, max, step)
    if count == 0:
        raise ValueError("No coin candidates in range")

    if step is None:
        if min == max:
            return min
        return rng.randint(min, max)

    # With a step: one candidate returns first with no draw.
    if count == 1:
        return first
    return first + step * rng.randrange(count)


def format_coin_range(item: Any) -> str:
    """Format a coin range for display, e.g. "5 gp to 50 gp, rounded to 25 gp".

    Returns ``""`` when there is no range.  Uses :func:`ledger.coins.format_coins`
    on each end.  Min = 0 reads "0 cp".  Takes an Item or any object with
    ``coins_min_cp``, ``coins_max_cp`` and ``coins_round_cp`` attributes.
    """

    min_cp = getattr(item, "coins_min_cp", None)
    max_cp = getattr(item, "coins_max_cp", None)
    step_cp = getattr(item, "coins_round_cp", None)

    if min_cp is None and max_cp is None:
        return ""

    if min_cp is None or max_cp is None:
        return ""

    min_text = format_coins(min_cp)
    max_text = format_coins(max_cp)

    if min_cp == max_cp:
        text = min_text
    else:
        text = f"{min_text} to {max_text}"

    if step_cp is not None:
        step_text = format_coins(step_cp)
        text = f"{text}, rounded to {step_text}"

    return text
