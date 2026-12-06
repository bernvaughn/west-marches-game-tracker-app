"""Coin range helpers for seeding.

Pure functions with no database access.  All amounts are in copper pieces.
"""

from typing import Any

from items.coin_range import validate_coin_range

COIN_RANGE_KEYS = ("coins_min_cp", "coins_max_cp", "coins_round_cp")


def coin_range_fields(spec: dict[str, Any]) -> dict[str, int]:
    """Return the coin range keys present in ``spec`` after validation.

    Only keys that are in ``spec`` are returned.  If ``spec`` has no coin range
    keys, returns an empty dict.  Raises ``ValidationError`` with field-keyed
    messages if the values are invalid.
    """
    min_cp = spec.get("coins_min_cp")
    max_cp = spec.get("coins_max_cp")
    round_cp = spec.get("coins_round_cp")

    if min_cp is None and max_cp is None and round_cp is None:
        return {}

    validate_coin_range(min_cp, max_cp, round_cp)

    result = {}
    if min_cp is not None:
        result["coins_min_cp"] = min_cp
    if max_cp is not None:
        result["coins_max_cp"] = max_cp
    if round_cp is not None:
        result["coins_round_cp"] = round_cp
    return result
