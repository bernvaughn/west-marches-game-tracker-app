"""Most common species card (U179)."""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters
from player_characters.stats.mix import label, tally, top_rows
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Top 10 most common species among counted characters."""
    rows = top_rows(tally([label(char, "species") for char in counted_characters(club)]))
    return {"rows": rows}


CARD = Card(
    key="species",
    title="Most common species",
    blurb="How many characters of each species the club has.",
    audience="all",
    position=50,
    build=build,
    template="player_characters/stats/cards/species.html",
)
