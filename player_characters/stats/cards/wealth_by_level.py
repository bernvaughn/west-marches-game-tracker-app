"""Wealth by level card (U183).

Shows average coins and average held item value per character level.
Levels with fewer than 2 characters are excluded (privacy rule).
"""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import coin_balances, counted_characters, item_values
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Build wealth by level data.

    Groups counted characters by level, computes averages in whole copper
    (floor division), and returns rows sorted by level ascending.
    Levels with fewer than 2 characters are dropped.
    Characters without a level (None) are skipped.
    """
    characters = counted_characters(club)
    coins = coin_balances(club)
    values = item_values(club)

    # Group by level: level -> (count, total_coins, total_item_value)
    level_data: dict[int, tuple[int, int, int]] = {}
    for char in characters:
        level = char.level
        if level is None:
            continue
        char_coins = coins.get(char.pk, 0)
        char_value = values.get(char.pk, 0)
        if level in level_data:
            count, total_coins, total_value = level_data[level]
            level_data[level] = (count + 1, total_coins + char_coins, total_value + char_value)
        else:
            level_data[level] = (1, char_coins, char_value)

    # Build rows, dropping levels with < 2 characters
    rows = []
    for level in sorted(level_data.keys()):
        count, total_coins, total_value = level_data[level]
        if count < 2:
            continue
        avg_coins = total_coins // count
        avg_item_value = total_value // count
        rows.append(
            {
                "level": level,
                "count": count,
                "avg_coins": avg_coins,
                "avg_item_value": avg_item_value,
            }
        )

    if not rows:
        return {}

    return {"rows": rows}


CARD = Card(
    key="wealth_by_level",
    title="Wealth by level",
    blurb="Average coins and held item value at each level.",
    audience="all",
    position=100,
    build=build,
    template="player_characters/stats/cards/wealth_by_level.html",
)
