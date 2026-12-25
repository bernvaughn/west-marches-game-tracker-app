"""Player stalls (U66): a character lists junk for other players to buy at base value."""

from dataclasses import dataclass

from django.db import transaction

from items.services import StackedPricingService
from ledger.services import Line, held_items, item_quantities, record_many
from player_characters.life import (
    InventoryLocked,
    LifeError,
    inventory_lock_reason,
    require_can_buy,
    require_can_sell,
)

from . import junk, stall_notices
from .models import Character


class PlayerShopError(Exception):
    pass


@dataclass(frozen=True)
class ListedRow:
    item: object
    quantity: int
    price: int


def stall_block_reason(item, has_slots=None):
    """Why an item cannot be sold in a stall, or "". `has_slots` skips the slot query."""
    if item.value_cp == 0:
        return "This item has no value, so it cannot be sold."
    if item.is_container:
        if has_slots is None:
            has_slots = item.slots.exists()
        if has_slots or (item.coins_min_cp is not None and item.coins_max_cp is not None):
            return "This item holds coins or items, so it cannot be sold in a stall."
    return ""


def stall_price(item, units):
    """Price of a whole stall listing: sale_price at 100%, computed once for the quantity."""
    return StackedPricingService.sale_price(item, units, 100)


def listed_rows(character):
    """Junk the stall offers: min(junk quantity, owned - held). Empty when closed or locked."""
    if not character.shop_open or character.is_dead or character.is_archived:
        return []
    if character.owner and character.owner.deactivated_at is not None:
        return []
    if inventory_lock_reason(character):
        return []
    held = held_items(character)
    owned = item_quantities(character)
    rows = []
    for row in junk.get_junk_summary(character)["rows"]:
        if stall_block_reason(row.item):
            continue
        available = owned.get(row.item.pk, 0) - held.get(row.item.pk, 0)
        quantity = min(row.quantity, available)
        if quantity > 0:
            rows.append(
                ListedRow(item=row.item, quantity=quantity, price=stall_price(row.item, quantity))
            )
    return rows


def has_listing(character):
    return bool(listed_rows(character))


def for_sale_count(character):
    """Number of different items for sale now. Matches the cards on the stall page."""
    return len(listed_rows(character))


def listed_quantity(character):
    return sum(r.quantity for r in listed_rows(character))


def buy_from(buyer, seller, item, quantity, actor=None):
    """Buy `quantity` of `item` from the seller's stall at base value. All or nothing.

    Raises PlayerShopError, or ledger InsufficientFunds.
    """
    if quantity < 1:
        raise PlayerShopError("Enter a quantity of 1 or more.")
    with transaction.atomic():
        seller = Character.objects.select_related("owner").get(pk=seller.pk)
        require_can_buy(buyer)
        try:
            require_can_sell(seller)
        except InventoryLocked:
            raise PlayerShopError(
                f"{seller.name}'s stall is closed until the seller claims their starting items."
            ) from None
        except LifeError:
            raise PlayerShopError("This stall is closed.") from None
        if buyer.club_id != seller.club_id or item.club_id != seller.club_id:
            raise PlayerShopError("This stall is not in your club.")
        if buyer.owner_id == seller.owner_id:
            raise PlayerShopError("This is your stall.")
        if not seller.shop_open or (seller.owner and seller.owner.deactivated_at is not None):
            raise PlayerShopError("This stall is closed.")
        reason = stall_block_reason(item)
        if reason:
            raise PlayerShopError(reason)
        listed = next((r.quantity for r in listed_rows(seller) if r.item.pk == item.pk), 0)
        if quantity > listed:
            raise PlayerShopError(
                f"Already sold: only {listed} for sale." if listed else "Not for sale any more."
            )
        price = stall_price(item, quantity)
        label = StackedPricingService.unit_label(item, quantity)
        if price == 0:
            if item.is_stacked:
                raise PlayerShopError(f"{label} costs 0 cp at this stall.")
            raise PlayerShopError("This item has no value, so it cannot be sold.")
        notice = stall_notices.open_sale_notice(seller)
        entries = record_many(
            [
                dict(
                    character=buyer,
                    kind="player_shop",
                    lines=[Line(coins=-price), Line(item=item, quantity=quantity)],
                    note=f"Bought {label} from {seller}'s stall",
                    actor=actor,
                    other_character=seller,
                ),
                dict(
                    character=seller,
                    kind="player_shop",
                    lines=[Line(coins=price), Line(item=item, quantity=-quantity)],
                    note=f"Sold {label} to {buyer} from your stall",
                    actor=actor,
                    other_character=buyer,
                ),
            ]
        )
        junk.reduce_junk(seller, {item: quantity})
        if notice is not None:
            stall_notices.refresh_sale_notice(notice, seller)
        return entries[0]
