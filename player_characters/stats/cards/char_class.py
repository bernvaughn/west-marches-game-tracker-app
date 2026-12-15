"""Most common classes card (U179, U358)."""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import added_class_names, counted_characters
from player_characters.stats.mix import label, tally, top_rows
from player_characters.stats.viewer import Viewer


def _labels(char, added: dict[int, list[str]]) -> list[str]:
    """The first class, then each added class, once per class."""
    seen: set[str] = set()
    labels: list[str] = []
    for text in [label(char, "char_class"), *added.get(char.pk, [])]:
        text = " ".join(text.split())
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            labels.append(text)
    return labels


def build(club: Club, viewer: Viewer) -> dict | None:
    """Top 10 most common classes. A multiclass character counts under each class."""
    added = added_class_names(club)
    labels = [text for char in counted_characters(club) for text in _labels(char, added)]
    return {"rows": top_rows(tally(labels))}


CARD = Card(
    key="class",
    title="Most common classes",
    blurb="How many characters have each class. A multiclass character counts under each.",
    audience="all",
    position=60,
    build=build,
    template="player_characters/stats/cards/char_class.html",
)
