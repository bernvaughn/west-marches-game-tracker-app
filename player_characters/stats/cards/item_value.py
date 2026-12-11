"""Item value card (U176): top 10 characters by total item value."""

from django.urls import reverse

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters, item_values
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Build the top 10 characters by item value."""
    chars = counted_characters(club)
    values = item_values(club)

    # Build rows with name, value, pk for characters with value > 0
    rows = []
    for char in chars:
        val = values.get(char.pk, 0)
        if val > 0:
            rows.append({"name": char.name, "value": val, "pk": char.pk})

    if not rows:
        return {"rows": []}

    from player_characters.stats.ranking import top_n

    ranked = top_n(rows, key=lambda r: r["value"], n=10)

    out_rows = []
    for r in ranked:
        row_data = {"rank": r.rank, "name": r.row["name"]}
        if viewer.sees_amounts:
            row_data["amount"] = r.row["value"]
        if viewer.is_staff:
            row_data["url"] = reverse("characters:detail", args=[club.slug, r.row["pk"]])
        out_rows.append(row_data)

    return {"rows": out_rows}


CARD = Card(
    key="item_value",
    title="Richest by item value",
    blurb="Top 10 characters by total value of items held",
    audience="all",
    position=20,
    build=build,
    template="player_characters/stats/cards/item_value.html",
)
