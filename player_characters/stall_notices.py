"""One notice for the seller of a stall sale, grouped over a short window."""

from datetime import timedelta

from django.utils import timezone

from items.services import StackedPricingService
from ledger.coins import format_coins
from ledger.models import LedgerEntry
from ledger.services import available_coins
from player_items.models import PlayerNotice

WINDOW = timedelta(minutes=10)


def open_sale_notice(seller):
    """The seller's open stall notice, or a new one. None when the seller has no owner."""
    if seller.owner_id is None:
        return None
    since = timezone.now() - WINDOW
    notice = (
        PlayerNotice.objects.filter(
            membership=seller.owner,
            character=seller,
            kind=PlayerNotice.Kind.STALL_SALE,
            dismissed_at__isnull=True,
            created__gte=since,
        )
        .order_by("-created", "-id")
        .first()
    )
    if notice is not None:
        return notice
    return PlayerNotice.objects.create(
        membership=seller.owner,
        club=seller.club,
        character=seller,
        kind=PlayerNotice.Kind.STALL_SALE,
        text="",
    )


def refresh_sale_notice(notice, seller):
    """Write the notice text from the seller's sales since the notice began."""
    entries = (
        LedgerEntry.objects.filter(
            character=seller, kind="player_shop", created__gte=notice.created
        )
        .select_related("other_character")
        .prefetch_related("lines__item")
        .order_by("created", "id")
    )
    sales = {}
    total = 0
    for entry in entries:
        coins = sum(line.coins for line in entry.lines.all())
        item_line = next((ln for ln in entry.lines.all() if ln.item_id), None)
        if coins <= 0 or item_line is None:
            continue
        key = (entry.other_character_id, item_line.item_id)
        buyer = entry.other_character.name if entry.other_character else "Someone"
        row = sales.setdefault(key, [buyer, item_line.item, 0, 0])
        row[2] += -item_line.quantity
        row[3] += coins
        total += coins
    parts = [
        f"{buyer} bought {StackedPricingService.unit_label(item, qty)} for {format_coins(cp)}"
        for buyer, item, qty, cp in sales.values()
    ]
    purse = f"{seller.name} now has {format_coins(available_coins(seller))}."
    if len(parts) == 1:
        buyer, item, qty, cp = next(iter(sales.values()))
        label = StackedPricingService.unit_label(item, qty)
        text = f"{buyer} bought {label} from {seller.name}'s stall for {format_coins(cp)}. {purse}"
    else:
        text = (
            f"Sales from {seller.name}'s stall: {'; '.join(parts)}. "
            f"Total: {format_coins(total)}. {purse}"
        )
    notice.text = text
    notice.save(update_fields=["text"])
