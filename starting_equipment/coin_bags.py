"""Shared coin bag table for starting equipment.

Pure module with no database access.  All amounts are in copper pieces.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CoinBag:
    """One coin bag band: name, level band, and coin range in cp."""

    name: str
    min_level: int
    max_level: int
    coins_min_cp: int
    coins_max_cp: int
    coins_round_cp: int | None

    @property
    def coin_range(self) -> dict[str, int | None]:
        """Return ``(coins_min_cp, coins_max_cp, coins_round_cp)`` as a dict."""
        return {
            "coins_min_cp": self.coins_min_cp,
            "coins_max_cp": self.coins_max_cp,
            "coins_round_cp": self.coins_round_cp,
        }


COIN_BAGS: tuple[CoinBag, ...] = (
    CoinBag(
        name="Coin Bag (Levels 2-4)",
        min_level=2,
        max_level=4,
        coins_min_cp=10_000,
        coins_max_cp=25_000,
        coins_round_cp=None,
    ),
    CoinBag(
        name="Coin Bag (Levels 5-10)",
        min_level=5,
        max_level=10,
        coins_min_cp=52_500,
        coins_max_cp=75_000,
        coins_round_cp=2_500,
    ),
    CoinBag(
        name="Coin Bag (Levels 11-16)",
        min_level=11,
        max_level=16,
        coins_min_cp=525_000,
        coins_max_cp=750_000,
        coins_round_cp=25_000,
    ),
    CoinBag(
        name="Coin Bag (Levels 17-20)",
        min_level=17,
        max_level=20,
        coins_min_cp=2_025_000,
        coins_max_cp=2_250_000,
        coins_round_cp=25_000,
    ),
)

OLD_SEEDED_COINS_CP: dict[str, int] = {
    "Coin Bag (Levels 2-4)": 25_000,
    "Coin Bag (Levels 5-10)": 50_000,
    "Coin Bag (Levels 11-16)": 75_000,
    "Coin Bag (Levels 17-20)": 100_000,
}


def bag_for_level(level: int | None) -> CoinBag | None:
    """Return the coin bag whose band holds ``level``, or ``None`` if none.

    Returns ``None`` for ``None``, 1 or below, or above 20.  A falsy level
    gives ``None``.
    """
    if not level:
        return None
    for bag in COIN_BAGS:
        if bag.min_level <= level <= bag.max_level:
            return bag
    return None



