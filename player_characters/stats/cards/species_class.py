"""Most common species / class pairs card (U179)."""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters
from player_characters.stats.mix import label, tally, top_rows
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Top 10 most common species / class pairs.

    Pairs use the first class only (U358).
    A character shows up only when it has both a species and a class.
    """
    pairs: list[str] = []
    for char in counted_characters(club):
        species = label(char, "species")
        char_class = label(char, "char_class")
        if species and char_class:
            pairs.append(f"{species} / {char_class}")
    return {"rows": top_rows(tally(pairs))}


CARD = Card(
    key="pair",
    title="Most common pairs",
    blurb="How many characters share each species / class combination.",
    audience="all",
    position=70,
    build=build,
    template="player_characters/stats/cards/species_class.html",
)
