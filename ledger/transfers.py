"""Move or remove coins and items between characters, in one atomic ledger write."""

from collections import defaultdict

from .models import LedgerEntry
from .services import LedgerError, Line, record_many


class TransferError(LedgerError):
    """A transfer rule refused the request."""


def _merge(coins, item_lines):
    if coins < 0:
        raise TransferError("Coins cannot be negative.")
    merged = defaultdict(int)
    items = {}
    for line in item_lines or ():
        if line.quantity <= 0:
            raise TransferError("Each item quantity must be above zero.")
        merged[line.item.pk] += line.quantity
        items[line.item.pk] = line.item
    if not coins and not merged:
        raise TransferError("Nothing to move.")
    return [(items[pk], q) for pk, q in merged.items()]


def _check_basics(club, source, note, coins, item_lines):
    note = (note or "").strip()
    if not note:
        raise TransferError("A note is required.")
    items = _merge(coins, item_lines)
    if source.club_id != club.pk:
        raise TransferError("The source character is not in this club.")
    return note, items


def _lines(coins, items, sign):
    lines = [Line(coins=sign * coins)] if coins else []
    lines += [Line(item=i, quantity=sign * q) for i, q in items]
    return lines


def transfer(
    *, club, source, target, coins=0, item_lines=(), actor, note, allow_dead_source=False, date=None
):
    """Move coins and items from source to target. Returns (source_entry, target_entry)."""
    from player_items.notices import notify_award, transfer_text

    note, items = _check_basics(club, source, note, coins, item_lines)
    if source.pk == target.pk:
        raise TransferError("Choose two different characters.")
    if target.club_id != club.pk:
        raise TransferError("The target character is not in this club.")
    if target.is_dead or target.is_archived:
        raise TransferError("The target character must be living and not archived.")
    if source.is_dead and not allow_dead_source:
        raise TransferError("The source character is dead.")
    out, into = record_many(
        [
            dict(
                character=source,
                kind=LedgerEntry.Kind.TRANSFER,
                lines=_lines(coins, items, -1),
                note=note,
                date=date,
                actor=actor,
                other_character=target,
            ),
            dict(
                character=target,
                kind=LedgerEntry.Kind.TRANSFER,
                lines=_lines(coins, items, 1),
                note=note,
                date=date,
                actor=actor,
                other_character=source,
            ),
        ]
    )
    notify_award(actor, target, transfer_text(actor, source, target, _lines(coins, items, 1), note))
    return out, into


def remove(*, club, source, coins=0, item_lines=(), actor, note, date=None):
    """Write a CONSUMED entry that takes coins and items off a character."""
    note, items = _check_basics(club, source, note, coins, item_lines)
    (entry,) = record_many(
        [
            dict(
                character=source,
                kind=LedgerEntry.Kind.CONSUMED,
                lines=_lines(coins, items, -1),
                note=note,
                date=date,
                actor=actor,
            )
        ]
    )
    return entry
