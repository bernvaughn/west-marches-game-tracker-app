"""Shared helpers for the rename service."""

from django.db.models import Sum

from accounts.models import Club
from items.models import Item


def get_related_objects_to_item():
    """Return all FK relations from other models to Item (for test validation)."""
    return list(Item._meta.related_objects)


def _get_non_retired_items(club: Club, name: str) -> list[Item]:
    """Get all non-retired items with this name in the club."""
    return list(Item.objects.filter(club=club, name=name, retired=False).order_by("pk"))


def _net_by_character(item: Item) -> dict[int, int]:
    """Return {character_id: net_quantity} for the item."""
    from ledger.models import LedgerLine

    rows = (
        LedgerLine.objects.filter(item=item)
        .values("entry__character_id")
        .annotate(total=Sum("quantity"))
    )
    return {r["entry__character_id"]: r["total"] or 0 for r in rows}
