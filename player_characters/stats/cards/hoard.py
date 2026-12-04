"""Hoard card (U177): top 10 characters by distinct item count."""

from django.urls import reverse

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters, item_holdings
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Build the top 10 characters by distinct item count."""
    chars = counted_characters(club)
    holdings = item_holdings(club)

    # Build rows with name, distinct count, pk for characters with items
    rows = []
    for char in chars:
        items = holdings.get(char.pk, {})
        distinct = len(items)
        if distinct > 0:
            rows.append({"name": char.name, "distinct": distinct, "pk": char.pk})

    if not rows:
        return {"rows": []}

    from player_characters.stats.ranking import top_n

    ranked = top_n(rows, key=lambda r: r["distinct"], n=10)

    out_rows = []
    for r in ranked:
        row_data = {"rank": r.rank, "name": r.row["name"]}
        if viewer.sees_amounts:
            row_data["amount"] = r.row["distinct"]
        if viewer.is_staff:
            row_data["url"] = reverse("characters:detail", args=[club.slug, r.row["pk"]])
        out_rows.append(row_data)

    return {"rows": out_rows}


CARD = Card(
    key="hoard",
    title="Most distinct items",
    blurb="Top 10 characters by number of different items held",
    audience="all",
    position=30,
    build=build,
    template="player_characters/stats/cards/hoard.html",
)
