"""Richest by coins card (U175)."""

from django.urls import reverse

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import coin_balances, counted_characters
from player_characters.stats.ranking import top_n
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Return top 10 characters by coin balance (richest).

    Players see only rank and name. Staff see amount and a link to the character sheet.
    Characters with 0 or fewer coins are excluded.
    """
    counted = counted_characters(club)
    balances = coin_balances(club)

    # Build rows with positive balances only
    rows = [
        {"id": c.pk, "name": c.name, "coins": balances[c.pk]} for c in counted if balances[c.pk] > 0
    ]

    ranked = top_n(rows, key=lambda r: r["coins"], n=10, descending=True)

    output_rows = []
    for r in ranked:
        row = {"rank": r.rank, "name": r.row["name"]}
        if viewer.sees_amounts:
            row["amount"] = r.row["coins"]
            row["url"] = reverse("characters:detail", args=[club.slug, r.row["id"]])
        output_rows.append(row)

    return {"rows": output_rows}


CARD = Card(
    key="coins_richest",
    title="Richest by coins",
    blurb="Top 10 characters by coin balance. Players see names only.",
    audience="all",
    position=10,
    build=build,
    template="player_characters/stats/cards/coins_richest.html",
)
