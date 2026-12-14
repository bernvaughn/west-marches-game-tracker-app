"""Enchantment lines at shops: queries, pricing and carry-over (U219, U222, U223)."""

from django.db.models.functions import Lower

from ledger.services import item_quantities
from player_characters.models import ItemNote, JunkMark

from .models import ShopEnchantment


def live_lines(shop):
    """The shop's lines whose enchantment is not retired, ordered by name pattern."""
    return (
        ShopEnchantment.objects.filter(shop=shop, enchantment__retired=False)
        .select_related("enchantment", "shop")
        .order_by(Lower("enchantment__name_pattern"), "pk")
    )


def offers_enchanting(shop):
    """True when the shop has at least one live line. Quantity does not matter."""
    return live_lines(shop).exists()


def line_sell_percent(line):
    """The line's sell percent, else the shop's."""
    return line.sell_percent if line.sell_percent is not None else line.shop.sell_percent


def enchant_price(line, units=1):
    """Price in cp for `units` enchanted, rounded up once from the total."""
    total = line.enchantment.flat_cp * units * line_sell_percent(line)
    return -(-total // 100)


def removal_buy_percent(shop, enchantment):
    """The shop line's buy percent for this enchantment if set, else the shop's."""
    line = ShopEnchantment.objects.filter(shop=shop, enchantment=enchantment).first()
    if line is not None and line.buy_percent is not None:
        return line.buy_percent
    return shop.buy_percent


def removal_credit(shop, item, units=1):
    """Credit in cp for removing the enchantment from `units` of item, rounded down once."""
    if item.enchantment_id is None:
        raise ValueError("This item has no enchantment to remove.")
    pct = removal_buy_percent(shop, item.enchantment)
    return item.enchantment.flat_cp * units * pct // 100


def carry_over(character, source, target):
    """Cut the source junk mark to units owned and copy the source note to the target."""
    owned = item_quantities(character).get(source.pk, 0)
    mark = JunkMark.objects.filter(character=character, item=source).first()
    if mark is not None:
        if owned <= 0:
            mark.delete()
        elif mark.quantity > owned:
            mark.quantity = owned
            mark.save(update_fields=["quantity"])
    note = ItemNote.objects.filter(character=character, item=source).first()
    if note is not None:
        ItemNote.objects.get_or_create(
            character=character, item=target, defaults={"text": note.text}
        )
