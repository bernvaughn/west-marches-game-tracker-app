"""Items nobody holds card (U184): active club items with no holder among counted characters."""

from accounts.models import Club
from items.models import Item
from player_characters.stats import Card
from player_characters.stats.data import item_holdings
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Build list of active items nobody holds."""
    # Collect all item IDs held by counted characters
    holdings = item_holdings(club)
    held_item_ids = set()
    for items in holdings.values():
        held_item_ids.update(items.keys())

    # Query active (not retired) club items not in held set
    unheld = Item.objects.filter(club=club, retired=False)
    unheld = unheld.exclude(pk__in=held_item_ids).order_by("name")
    names = list(unheld.values_list("name", flat=True))

    return {"names": names, "total": len(names)}


CARD = Card(
    key="items_nobody_holds",
    title="Items nobody holds",
    blurb="Active club items not held by any counted character",
    audience="staff",
    position=120,
    build=build,
    template="player_characters/stats/cards/items_nobody_holds.html",
)
