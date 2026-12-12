"""Most junk for sale card (U178).

Ranks counted characters with an open shop and listed junk by total listed
value, with the item count beside each row. Everyone sees amounts: players
already see these shops (U64), so amounts are real Python values in the
context, never stripped for this card.
"""

from django.urls import reverse

from accounts.models import Club
from player_characters.stats import Card, top_n
from player_characters.stats.data import counted_characters, junk_listings
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Build card context: up to 10 open shops ranked by total listed value."""
    listings = junk_listings(club)
    chars = {c.pk: c for c in counted_characters(club)}
    rows = []
    for pk, listing in listings.items():
        char = chars.get(pk)
        if char is None:
            # Defensive: junk_listings only covers counted characters, so this
            # does not happen in practice.
            continue
        rows.append(
            {
                "name": char.name,
                "count": listing.count,
                "total_cp": listing.total_cp,
                "url": reverse("shops:player_shop", args=[club.slug, pk]),
            }
        )
    ranked = top_n(rows, key=lambda r: r["total_cp"], n=10, name=lambda r: r["name"])
    return {
        "rows": [
            {
                "rank": r.rank,
                "name": r.row["name"],
                "count": r.row["count"],
                "total_cp": r.row["total_cp"],
                "url": r.row["url"],
            }
            for r in ranked
        ]
    }


CARD = Card(
    key="junk_for_sale",
    title="Most junk for sale",
    blurb="Open player shops ranked by total listed value.",
    audience="all",
    position=40,
    build=build,
    template="player_characters/stats/cards/junk_for_sale.html",
    feature="shops",
)
