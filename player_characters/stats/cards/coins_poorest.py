"""Poorest by coins card (U182). Staff only."""

from django.urls import reverse

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import coin_balances, counted_characters
from player_characters.stats.ranking import top_n
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Return bottom 10 characters by coin balance (poorest).

    Staff only. Includes characters with zero coins.
    Staff see amount and a link to the character sheet.
    """
    # Defensive: should not be called for non-staff due to cards_for filtering
    if not viewer.is_staff:
        return None

    counted = counted_characters(club)
    balances = coin_balances(club)

    # Build rows for all counted characters (including zero/negative)
    rows = [{"id": c.pk, "name": c.name, "coins": balances[c.pk]} for c in counted]

    ranked = top_n(rows, key=lambda r: r["coins"], n=10, descending=False)

    output_rows = []
    for r in ranked:
        output_rows.append(
            {
                "rank": r.rank,
                "name": r.row["name"],
                "amount": r.row["coins"],
                "url": reverse("characters:detail", args=[club.slug, r.row["id"]]),
            }
        )

    return {"rows": output_rows}


CARD = Card(
    key="coins_poorest",
    title="Poorest by coins",
    blurb="Bottom 10 characters by coin balance. Staff only; includes zero-coin characters.",
    audience="staff",
    position=110,
    build=build,
    template="player_characters/stats/cards/coins_poorest.html",
)
