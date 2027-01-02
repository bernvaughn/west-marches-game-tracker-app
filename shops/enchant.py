"""Enchant an owned item at a shop (U221, U222, U224)."""

from dataclasses import dataclass

from django.db import transaction
from django.db.models import F

from accounts.features import feature_enabled
from items.enchanting import eligible_bases, get_or_create_generated_item
from items.models import Item
from items.services import StackedPricingService
from ledger.services import Line, available_items, record
from play_sessions.core import club_today
from player_characters.life import require_can_buy
from player_characters.models import Character, JunkMark
from shops.enchant_lines import carry_over, enchant_price
from shops.models import ShopEnchantment
from shops.selling import ShopsOff
from shops.services import (
    AlreadySold,
    NotStocked,
    PriceChanged,
    ShopClosed,
    ShopError,
    is_open,
)


@dataclass(frozen=True)
class EnchantRow:
    item: Item
    available: int
    junk: int
    quests: list


def enchantable_rows(character, line):
    """Owned items with available units that the line's enchantment can go on."""
    if character is None:
        return []
    avail = {pk: n for pk, n in available_items(character).items() if n > 0}
    if not avail:
        return []
    items = list(eligible_bases(character.club, line.enchantment).filter(pk__in=list(avail)))
    marks = dict(
        JunkMark.objects.filter(character=character, item__in=items).values_list(
            "item_id", "quantity"
        )
    )
    from quests.services import needed_by_open_quests

    needed = needed_by_open_quests(character)
    rows = [
        EnchantRow(
            item=item,
            available=avail[item.pk],
            junk=min(marks.get(item.pk, 0), avail[item.pk]),
            quests=needed.get(item.pk, []),
        )
        for item in items
    ]
    rows.sort(key=lambda r: (r.junk >= r.available, r.item.name.lower(), r.item.pk))
    return rows


def enchant(character, line, base, units=1, choice="", actor=None, today=None, expected_price=None):
    """Enchant `units` of an owned base item with a shop line. All or nothing."""
    require_can_buy(character)
    if not feature_enabled(character.club, "shops"):
        raise ShopsOff("Shops are turned off for this club.")
    today = today or club_today(character.club)
    if units < 1:
        raise ShopError("Quantity must be at least 1.")
    if not base.is_stacked and units != 1:
        raise ShopError("A plain item enchants one unit.")
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        require_can_buy(locked)
        line = ShopEnchantment.objects.select_for_update().get(pk=line.pk)
        shop = line.shop
        enchantment = line.enchantment
        if shop.club_id != character.club_id or base.club_id != character.club_id:
            raise NotStocked()
        if not is_open(shop, today):
            raise ShopClosed()
        if enchantment.retired:
            raise ShopError("This enchantment is no longer offered.")
        price = enchant_price(line, units)
        if expected_price is not None and expected_price != price:
            raise PriceChanged(expected=expected_price, current=price)
        if line.quantity is not None:
            updated = ShopEnchantment.objects.filter(pk=line.pk, quantity__gte=1).update(
                quantity=F("quantity") - 1
            )
            if updated == 0:
                raise AlreadySold()
        generated = get_or_create_generated_item(base, enchantment, choice=choice, actor=actor)
        lines = [Line(item=base, quantity=-units), Line(item=generated, quantity=units)]
        if price > 0:
            lines.append(Line(coins=-price))
        entry = record(
            character,
            "enchanted",
            lines,
            note=(
                f"Enchanted {StackedPricingService.unit_label(base, units)} "
                f"into {generated.name} at {shop}"
            ),
            actor=actor,
            shop=shop,
        )
        carry_over(character, base, generated)
        return entry
