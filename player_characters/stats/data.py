"""Data helpers for stats cards (U174).

Added classes of multiclass characters come from ``added_class_names`` (U358).
All functions take a ``club`` and return pre-aggregated data.
A request-scoped ``ContextVar`` cache avoids repeated queries within one request.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from django.db.models import Sum

from downtime.models import DowntimePointEntry
from items.services import StackedPricingService
from ledger.models import LedgerLine
from player_characters.models import Character, CharacterAddedClass
from player_characters.player_shop import listed_rows

# Request-scoped cache: key -> (function_name, club_pk) -> result
_stats_cache: ContextVar[dict[tuple[str, int], Any] | None] = ContextVar(
    "_stats_cache", default=None
)


@contextmanager
def stats_cache():
    """Context manager that activates the request cache.

    Usage in a view::

        with stats_cache():
            data = counted_characters(club)
            # second call uses cached result

    Outside a scope, every call computes fresh (so direct test calls work).
    """
    token = _stats_cache.set({})
    try:
        yield
    finally:
        _stats_cache.reset(token)


def _get_cached(key: tuple[str, int], compute: callable) -> Any:
    """Get a value from the request cache, or compute and store it."""
    cache = _stats_cache.get()
    if cache is not None:
        if key in cache:
            return cache[key]
        result = compute()
        cache[key] = result
        return result
    # No active scope: compute fresh
    return compute()


def counted_characters(club) -> list[Character]:
    """All alive, unarchived characters in the club.

    Returns a list (not a queryset) so the result is safe to cache.
    Ordered by name. Includes species_option, class_option for display.
    """
    key = ("counted_characters", club.pk)

    def compute():
        return list(
            Character.objects.filter(club=club, died_on__isnull=True, archived_at__isnull=True)
            .select_related("species_option", "class_option")
            .order_by("name")
        )

    return _get_cached(key, compute)


def added_class_names(club) -> dict[int, list[str]]:
    """Added class names per counted character, in the order they were added (U358).

    One query for all counted characters. Characters with no added class are absent.
    Archived club classes still count.
    """
    key = ("added_class_names", club.pk)

    def compute():
        char_ids = [c.pk for c in counted_characters(club)]
        if not char_ids:
            return {}
        rows = (
            CharacterAddedClass.objects.filter(character_id__in=char_ids)
            .order_by("character_id", "position", "id")
            .values_list("character_id", "character_class__name")
        )
        names: dict[int, list[str]] = {}
        for char_id, name in rows:
            names.setdefault(char_id, []).append(name)
        return names

    return _get_cached(key, compute)


def coin_balances(club) -> dict[int, int]:
    """Total copper per character (including 0 for characters with no ledger lines).

    One grouped query over LedgerLine. Characters with no lines get 0.
    """
    key = ("coin_balances", club.pk)

    def compute():
        counted = counted_characters(club)
        char_ids = [c.pk for c in counted]
        rows = (
            LedgerLine.objects.filter(entry__character_id__in=char_ids)
            .values("entry__character_id")
            .annotate(total=Sum("coins"))
        )
        balances = {r["entry__character_id"]: r["total"] or 0 for r in rows}
        # Ensure all counted characters appear (with 0 if no lines)
        return {cid: balances.get(cid, 0) for cid in char_ids}

    return _get_cached(key, compute)


def item_holdings(club) -> dict[int, dict[int, int]]:
    """Items held per character: {char_id: {item_id: qty}}.

    One grouped query on lines with item__isnull=False. Drops zero/negative qty.
    """
    key = ("item_holdings", club.pk)

    def compute():
        counted = counted_characters(club)
        char_ids = [c.pk for c in counted]
        rows = (
            LedgerLine.objects.filter(entry__character_id__in=char_ids, item__isnull=False)
            .values("entry__character_id", "item_id")
            .annotate(total=Sum("quantity"))
        )
        holdings: dict[int, dict[int, int]] = {}
        for r in rows:
            qty = r["total"] or 0
            if qty > 0:
                holdings.setdefault(r["entry__character_id"], {})[r["item_id"]] = qty
        # Ensure all counted characters appear (with empty dict if no items)
        return {cid: holdings.get(cid, {}) for cid in char_ids}

    return _get_cached(key, compute)


def item_values(club) -> dict[int, int]:
    """Total item value (copper) per character.

    Uses item_holdings plus one query for the items (club-scoped).
    Stacked items use StackedPricingService.sale_price(item, qty, 100).
    Non-stacked use value_cp * qty. Matches junk._base_value rule.
    """
    key = ("item_values", club.pk)

    def compute():
        from items.models import Item

        holdings = item_holdings(club)
        # Collect all item IDs held by counted characters
        all_item_ids = set()
        for items in holdings.values():
            all_item_ids.update(items.keys())
        if not all_item_ids:
            return {cid: 0 for cid in holdings.keys()}

        # Fetch items in one query, club-scoped
        items = Item.objects.filter(club=club, pk__in=all_item_ids).in_bulk()
        values: dict[int, int] = {}
        for cid, items_dict in holdings.items():
            total = 0
            for item_id, qty in items_dict.items():
                item = items.get(item_id)
                if item is None:
                    continue
                if item.is_stacked:
                    total += StackedPricingService.sale_price(item, qty, 100)
                else:
                    total += item.value_cp * qty
            values[cid] = total
        return values

    return _get_cached(key, compute)


@dataclass(frozen=True, slots=True)
class JunkListing:
    """Junk summary for one character."""

    count: int
    total_cp: int


def junk_listings(club) -> dict[int, JunkListing]:
    """Junk for sale per character (only shop_open characters).

    For each counted character with shop_open, calls player_shop.listed_rows.
    Skips empty results. ``row.price`` is already the base value (stall_price
    = sale_price at 100%), so total = sum(row.price). Count = sum(row.quantity).
    """
    key = ("junk_listings", club.pk)

    def compute():
        counted = counted_characters(club)
        result: dict[int, JunkListing] = {}
        for char in counted:
            if not char.shop_open:
                continue
            rows = listed_rows(char)
            if not rows:
                continue
            total_qty = sum(r.quantity for r in rows)
            total_cp = sum(r.price for r in rows)
            result[char.pk] = JunkListing(count=total_qty, total_cp=total_cp)
        return result

    return _get_cached(key, compute)


def downtime_balances(club) -> dict[int, int]:
    """Total downtime points per character (sum of deltas).

    One grouped query on DowntimePointEntry for counted characters.
    """
    key = ("downtime_balances", club.pk)

    def compute():
        counted = counted_characters(club)
        char_ids = [c.pk for c in counted]
        rows = (
            DowntimePointEntry.objects.filter(character_id__in=char_ids)
            .values("character_id")
            .annotate(total=Sum("delta"))
        )
        balances = {r["character_id"]: r["total"] or 0 for r in rows}
        return {cid: balances.get(cid, 0) for cid in char_ids}

    return _get_cached(key, compute)
