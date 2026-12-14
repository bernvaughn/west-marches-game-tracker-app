"""Which items a shop buys, and at what buy %. Imports only models."""

from shops.models import Shop, ShopBuyEntry, ShopStock


def buy_terms(shop, items):
    """Return {item_id: buy % or None}. None means the shop refuses the item.

    Everything and Stocked only price by stock override, else shop default.
    Whitelist only prices by buy list entry first. The buy list is read only
    in Whitelist mode; entries are kept in every mode.
    """
    ids = {item.pk for item in items}
    stock = {}
    for row in ShopStock.objects.filter(shop=shop, item_id__in=ids).order_by("bundle_units", "pk"):
        # The smallest bundle line wins; later lines do not replace it.
        stock.setdefault(row.item_id, row)
    entries = {}
    if shop.buy_mode == Shop.BuyMode.WHITELIST:
        entries = {e.item_id: e for e in ShopBuyEntry.objects.filter(shop=shop, item_id__in=ids)}

    def stock_or_default(item_id):
        line = stock.get(item_id)
        if line is not None and line.buy_percent is not None:
            return line.buy_percent
        return shop.buy_percent

    terms = {}
    for item_id in ids:
        if shop.buy_mode == Shop.BuyMode.WHITELIST:
            entry = entries.get(item_id)
            if entry is None:
                terms[item_id] = None
            elif entry.buy_percent is not None:
                terms[item_id] = entry.buy_percent
            else:
                # The tag entry step goes here, once tag entries exist.
                terms[item_id] = stock_or_default(item_id)
        elif shop.buy_mode == Shop.BuyMode.STOCKED and item_id not in stock:
            terms[item_id] = None
        else:
            terms[item_id] = stock_or_default(item_id)
    return terms


def buy_percent_for(shop, item):
    """Buy % for one item, or None when the shop refuses it."""
    return buy_terms(shop, [item])[item.pk]


def shop_buys(shop, item):
    return buy_percent_for(shop, item) is not None
