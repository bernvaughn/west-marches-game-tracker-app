"""Private example card to prove discovery (U174).

Hidden from the page (name starts with "_"). The discovery test uses
``include_private=True`` to find it.
"""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Return a simple count of counted characters."""
    return {"count": len(counted_characters(club))}


CARD = Card(
    key="example",
    title="Example Stat",
    blurb="Private card used only by the discovery test.",
    audience="all",
    position=0,
    build=build,
    template="player_characters/stats/cards/_example.html",
)
