"""Downtime points card (U181)."""

from accounts.models import Club
from player_characters.stats import Card
from player_characters.stats.data import counted_characters, downtime_balances
from player_characters.stats.viewer import Viewer


def build(club: Club, viewer: Viewer) -> dict | None:
    """Owners with unspent downtime points and the total unspent points.

    Staff also see the characters with points, linked to their sheets.
    Players never see character names or owner details.
    """
    balances = downtime_balances(club)
    chars = [char for char in counted_characters(club) if balances.get(char.pk, 0) > 0]

    owners = {char.owner_id for char in chars}
    total = sum(balances[char.pk] for char in chars)

    data: dict = {"owners": len(owners), "total": total}
    if viewer.is_staff:
        data["characters"] = sorted(
            ({"pk": char.pk, "name": char.name, "points": balances[char.pk]} for char in chars),
            key=lambda row: (-row["points"], row["name"]),
        )
    return data


CARD = Card(
    key="downtime",
    title="Downtime points",
    blurb="Players with unspent downtime points and the total unspent.",
    audience="all",
    position=90,
    build=build,
    template="player_characters/stats/cards/downtime_points.html",
    feature="downtime",
)
