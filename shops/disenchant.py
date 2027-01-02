"""Remove an enchantment at a shop that offers enchanting (U223, U224)."""

from dataclasses import dataclass

from django.db import transaction

from accounts.features import feature_enabled
from items.models import Item
from items.services import StackedPricingService
from ledger.services import Line, available_items, record
from play_sessions.core import club_today
from player_characters.life import require_can_buy
from player_characters.models import Character

from .enchant_lines import carry_over, offers_enchanting, removal_credit
from .selling import ShopsOff
from .services import PriceChanged, ShopClosed, ShopError, is_open


@dataclass(frozen=True)
class RemovableRow:
    """One owned generated item, with the credit for one unit or a refusal reason."""

    item: Item
    base: Item | None
    available: int
    credit: int
    reason: str


def _refusal(item):
    """The reason an item's enchantment cannot be removed, or an empty string."""
    if item.base_item_id is None:
        return f"{item.name} has no base item, so its magic cannot be removed."
    if item.enchantment is None or item.enchantment.cannot_be_removed:
        return f"{item.name} cannot be removed."
    return ""


def removable_rows(character, shop):
    """Owned generated items with available units, each with its credit or a reason."""
    counts = {pk: n for pk, n in available_items(character).items() if n > 0}
    items = (
        Item.objects.filter(pk__in=counts, base_item__isnull=False)
        .select_related("base_item", "enchantment")
        .order_by("name", "pk")
    )
    rows = []
    for item in items:
        reason = _refusal(item)
        credit = 0 if reason or item.enchantment_id is None else removal_credit(shop, item, 1)
        rows.append(RemovableRow(item, item.base_item, counts[item.pk], credit, reason))
    return rows


def remove_enchantment(
    character, shop, item, units=1, actor=None, today=None, expected_credit=None
):
    """Turn `units` of a generated item back into its base item for a credit."""
    require_can_buy(character)
    if not feature_enabled(shop.club, "shops"):
        raise ShopsOff("Shops are turned off for this club.")
    if shop.club_id != character.club_id or item.club_id != character.club_id:
        raise ShopError("This shop and item are not in the character's club.")
    if item.base_item_id is None:
        raise ShopError(_refusal(item))
    if item.enchantment is None or item.enchantment.cannot_be_removed:
        raise ShopError(_refusal(item))
    if units < 1 or (not item.is_stacked and units != 1):
        raise ShopError("Quantity must be at least 1." if units < 1 else "Remove one at a time.")
    today = today or club_today(shop.club)
    with transaction.atomic():
        Character.objects.select_for_update().get(pk=character.pk)
        if not is_open(shop, today):
            raise ShopClosed()
        if not offers_enchanting(shop):
            raise ShopError("This shop does not remove enchantments.")
        credit = removal_credit(shop, item, units)
        if expected_credit is not None and expected_credit != credit:
            raise PriceChanged(expected=expected_credit, current=credit)
        base = item.base_item
        lines = [Line(item=item, quantity=-units), Line(item=base, quantity=units)]
        if credit:
            lines.append(Line(coins=credit))
        entry = record(
            character,
            "disenchanted",
            lines,
            note=(
                "Removed the enchantment from "
                f"{StackedPricingService.unit_label(item, units)} at {shop}"
            ),
            actor=actor,
            shop=shop,
        )
        carry_over(character, item, base)
    return entry
