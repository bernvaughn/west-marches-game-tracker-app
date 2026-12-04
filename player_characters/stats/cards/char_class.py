"""Most common classes card (U179)."""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters
from player_characters.stats.mix import label, tally, top_rows
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Top 10 most common classes among counted characters."""
    rows = top_rows(tally([label(char, "char_class") for char in counted_characters(club)]))
    return {"rows": rows}


CARD = Card(
    key="class",
    title="Most common classes",
    blurb="How many characters of each class the club has.",
    audience="all",
    position=60,
    build=build,
    template="player_characters/stats/cards/char_class.html",
)
