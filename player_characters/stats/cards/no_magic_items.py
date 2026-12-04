"""No magic items card (U185): counted characters holding no item with a magic type."""

from django.urls import reverse

from accounts.models import Club
from items.models import Item
from player_characters.stats import Card
from player_characters.stats.data import counted_characters, item_holdings
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Build list of characters with no magic items."""
    # Get all item IDs that have a non-empty magic_type
    magic_item_ids = set(
        Item.objects.filter(club=club).exclude(magic_type="").values_list("pk", flat=True)
    )

    chars = counted_characters(club)
    holdings = item_holdings(club)

    rows = []
    for char in chars:
        char_items = holdings.get(char.pk, {})
        # Check if any held item is magical
        has_magic = any(item_id in magic_item_ids for item_id in char_items.keys())
        if not has_magic:
            rows.append({"name": char.name, "level": char.level, "pk": char.pk})

    # Sort by name, then level
    rows.sort(key=lambda r: (r["name"].lower(), r["level"]))

    out_rows = []
    for row in rows:
        row_data = {"name": row["name"], "level": row["level"]}
        if viewer.is_staff:
            row_data["url"] = reverse("characters:detail", args=[club.slug, row["pk"]])
        out_rows.append(row_data)

    return {"rows": out_rows}


CARD = Card(
    key="no_magic_items",
    title="No magic items",
    blurb="Characters holding no item with a magic type",
    audience="staff",
    position=130,
    build=build,
    template="player_characters/stats/cards/no_magic_items.html",
)
