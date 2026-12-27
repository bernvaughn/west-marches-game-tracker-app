"""Junk marks (U47): items a character set aside to sell in one go."""

from dataclasses import dataclass
from types import MappingProxyType

from django.db.models import Sum

from core import request_memo
from core.request_memo import memo
from items.services import StackedPricingService
from ledger.models import LedgerLine
from ledger.services import item_quantities
from shops.selling import sale_total

from .access import require_inventory_access
from .life import require_can_sell
from .models import JunkMark


class JunkError(Exception):
    pass


@dataclass(frozen=True)
class JunkRow:
    item: object
    quantity: int
    owned: int


def junk_rows(character):
    """Marked items with quantity capped at the number owned. Zero rows are left out.

    Returns a tuple, because the answer is shared within one request.
    """
    if getattr(character, "pk", None) is None:
        return _junk_rows(character)
    return memo(("junk_rows", character.pk), lambda: _junk_rows(character))


def _junk_rows(character):
    marks = list(JunkMark.objects.filter(character=character).select_related("item"))
    if not marks:
        return ()
    return _rows_from(marks, item_quantities(character))


def _rows_from(marks, owned):
    rows = []
    for mark in marks:
        have = max(owned.get(mark.item_id, 0), 0)
        quantity = min(mark.quantity, have)
        if quantity > 0:
            rows.append(JunkRow(item=mark.item, quantity=quantity, owned=have))
    rows.sort(key=lambda r: (r.item.name, r.item.pk))
    return tuple(rows)


def prime_junk_rows(characters):
    """Store the junk rows of each character in the request memo with grouped queries."""
    if not request_memo.is_active():
        return
    todo = [c for c in characters if c.pk and not request_memo.has(("junk_rows", c.pk))]
    if not todo:
        return
    by_character = {}
    for mark in JunkMark.objects.filter(character__in=todo).select_related("item"):
        by_character.setdefault(mark.character_id, []).append(mark)
    owned = {}
    if by_character:
        item_ids = {m.item_id for marks in by_character.values() for m in marks}
        rows = (
            LedgerLine.objects.filter(entry__character__in=list(by_character), item_id__in=item_ids)
            .values("entry__character_id", "item_id")
            .annotate(total=Sum("quantity"))
        )
        for r in rows:
            owned.setdefault(r["entry__character_id"], {})[r["item_id"]] = r["total"]
    for c in todo:
        marks = by_character.get(c.pk)
        value = _rows_from(marks, owned.get(c.pk, {})) if marks else ()
        memo(("junk_rows", c.pk), lambda value=value: value)


def units_value(item, qty):
    """Value of `qty` units of `item` at full price (buy percent 100)."""
    if item.is_stacked:
        return StackedPricingService.sale_price(item, qty, 100)
    return item.value_cp * qty


def junk_value(character, rows=None):
    rows = junk_rows(character) if rows is None else rows
    return sum(units_value(r.item, r.quantity) for r in rows)


def junk_value_at(character, shop, rows=None):
    """Total this shop pays for the junk, using its buy percentages."""
    rows = junk_rows(character) if rows is None else rows
    if not rows:
        return 0
    return sum(sale_total(shop, r.item, r.quantity) for r in rows)


def get_junk_summary(character):
    """
    Unified junk summary for a character.

    Returns a dict with:
    - rows: tuple[JunkRow] - all junk rows
    - count: int - number of junk item types
    - value: int - total junk value at full price (100% buy percent)
    - value_at_shop: Callable[[Shop], int] - function that returns total value at a specific shop

    The mapping is read-only, because it is shared within one request.
    """
    if getattr(character, "pk", None) is None:
        return _junk_summary(character)
    return memo(("get_junk_summary", character.pk), lambda: _junk_summary(character))


def _junk_summary(character):
    rows = junk_rows(character)
    count = len(rows)
    value = junk_value(character, rows)

    def value_at_shop(shop):
        return junk_value_at(character, shop, rows)

    return MappingProxyType(
        {
            "rows": rows,
            "count": count,
            "value": value,
            "value_at_shop": value_at_shop,
        }
    )


def set_junk(character, item, quantity, actor):
    """Mark, change or (quantity 0) unmark junk. Owner, GM or club admin only."""
    require_inventory_access(actor, character)
    require_can_sell(character)
    if item.club_id != character.club_id:
        raise JunkError("This item is not in the character's club.")
    if quantity < 0:
        raise JunkError("Junk quantity cannot be negative.")
    owned = item_quantities(character).get(item.pk, 0)
    if quantity > owned:
        if owned < 1:
            raise JunkError(f"{character} owns no {item.name}.")
        raise JunkError(f"{character} owns only {StackedPricingService.unit_label(item, owned)}.")
    if quantity == 0:
        JunkMark.objects.filter(character=character, item=item).delete()
        return None
    mark, _ = JunkMark.objects.update_or_create(
        character=character, item=item, defaults={"quantity": quantity}
    )
    return mark


def reduce_junk(character, sold):
    """Lower marks by the sold quantities. `sold` maps item to quantity."""
    for item, quantity in sold.items():
        mark = JunkMark.objects.filter(character=character, item=item).first()
        if mark is None:
            continue
        left = mark.quantity - quantity
        if left > 0:
            mark.quantity = left
            mark.save(update_fields=["quantity"])
        else:
            mark.delete()
