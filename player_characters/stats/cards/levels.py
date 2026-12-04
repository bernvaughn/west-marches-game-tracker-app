"""Characters by level card (U180)."""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Count characters per level, lowest level first, with a progress bar."""
    counts: dict[int, int] = {}
    for char in counted_characters(club):
        if char.level is None:
            continue
        counts[char.level] = counts.get(char.level, 0) + 1

    if not counts:
        return {"rows": []}

    max_count = max(counts.values())
    rows = [
        {"level": level, "count": count, "max": max_count}
        for level, count in sorted(counts.items())
    ]
    return {"rows": rows}


CARD = Card(
    key="levels",
    title="Characters by level",
    blurb="How many characters are at each level, lowest first.",
    audience="all",
    position=80,
    build=build,
    template="player_characters/stats/cards/levels.html",
)
