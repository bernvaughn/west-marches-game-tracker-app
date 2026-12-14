"""Which items a shop buys, and at what buy %. Imports only models."""

from items.models import Item
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry, ShopStock


def buy_terms(shop, items):
    """Return {item_id: buy % or None}. None means the shop refuses the item.

    Everything and Stocked only price by stock override, else shop default.
    Whitelist only buys listed items and items with a listed, active tag.
    The buy % is the item entry %, else the highest matching tag entry %,
    else the stock override, else the shop default. Tags match by tag, never
    by the traits text. The list is read only in Whitelist mode; entries are
    kept in every mode.
    """
    ids = {item.pk for item in items}
    stock = {}
    for row in ShopStock.objects.filter(shop=shop, item_id__in=ids).order_by("bundle_units", "pk"):
        # The smallest bundle line wins; later lines do not replace it.
        stock.setdefault(row.item_id, row)
    entries = {}
    tag_percents = {}
    if shop.buy_mode == Shop.BuyMode.WHITELIST:
        entries = {e.item_id: e for e in ShopBuyEntry.objects.filter(shop=shop, item_id__in=ids)}
        tag_percents = _tag_percents(shop, ids)

    def stock_or_default(item_id):
        line = stock.get(item_id)
        if line is not None and line.buy_percent is not None:
            return line.buy_percent
        return shop.buy_percent

    terms = {}
    for item_id in ids:
        if shop.buy_mode == Shop.BuyMode.WHITELIST:
            entry = entries.get(item_id)
            tag_hits = tag_percents.get(item_id)
            if entry is not None and entry.buy_percent is not None:
                terms[item_id] = entry.buy_percent
            elif entry is None and tag_hits is None:
                terms[item_id] = None
            else:
                rated = [p for p in tag_hits or [] if p is not None]
                terms[item_id] = max(rated) if rated else stock_or_default(item_id)
        elif shop.buy_mode == Shop.BuyMode.STOCKED and item_id not in stock:
            terms[item_id] = None
        else:
            terms[item_id] = stock_or_default(item_id)
    return terms


def _tag_percents(shop, item_ids):
    """Return {item_id: [tag entry buy %, ...]} for items with a listed, active tag."""
    by_tag = dict(
        ShopBuyTagEntry.objects.filter(shop=shop, tag__retired=False).values_list(
            "tag_id", "buy_percent"
        )
    )
    if not by_tag or not item_ids:
        return {}
    hits = {}
    links = Item.tags.through.objects.filter(item_id__in=item_ids, itemtag_id__in=by_tag)
    for item_id, tag_id in links.values_list("item_id", "itemtag_id"):
        hits.setdefault(item_id, []).append(by_tag[tag_id])
    return hits


def buy_percent_for(shop, item):
    """Buy % for one item, or None when the shop refuses it."""
    return buy_terms(shop, [item])[item.pk]


def shop_buys(shop, item):
    return buy_percent_for(shop, item) is not None
