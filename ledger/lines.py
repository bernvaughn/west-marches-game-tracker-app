"""Merge repeated item lines of a ledger entry, so every page lists each item once."""

from ledger.models import LedgerLine


def merge_item_lines(lines):
    """Merge item lines with the same item and the same sign into one unsaved line.

    Keep first-seen order. Lines without an item pass through. A +1 and a -1 of one
    item stay apart, so a history row never nets a reversal to zero.
    """
    out = []
    slot = {}
    for line in lines:
        if not line.item_id or not line.quantity:
            out.append(line)
            continue
        key = (line.item_id, line.quantity > 0)
        if key not in slot:
            slot[key] = len(out)
            out.append(line)
            continue
        first = out[slot[key]]
        out[slot[key]] = LedgerLine(
            entry_id=first.entry_id,
            item=first.item,
            quantity=first.quantity + line.quantity,
            coins=first.coins + line.coins,
        )
    return out


def merged_items(lines):
    """Return (item, quantity) per item, netted over all lines. Skip items that net to zero."""
    totals = {}
    for line in lines:
        if line.item_id:
            item, qty = totals.get(line.item_id, (line.item, 0))
            totals[line.item_id] = (item, qty + line.quantity)
    return [(item, qty) for item, qty in totals.values() if qty]
