"""Shops services package."""

# Re-export all public functions from shops.services._core module
from shops.services._core import (
    AlreadySold,
    NotStocked,
    PriceChanged,
    ShopClosed,
    ShopError,
    buy_price,
    closing_soon_on,
    format_vs_base_text,
    get_healing_potion_stock,
    has_healing_potions,
    is_open,
    is_sold_out,
    leave_dates,
    leave_notice,
    leaves_street_on,
    open_shops,
    ordered_shops,
    percent_price,
    sell_price,
    set_street_layout,
    set_street_order,
    shop_sort_key,
    sold_out_shop_ids,
)

# Export new junk selling functions
from shops.services.junk_selling import (
    build_junk_rows,
    execute_sell_junk,
    parse_sell_form,
)

__all__ = [
    # Original services
    "AlreadySold",
    "NotStocked",
    "PriceChanged",
    "ShopClosed",
    "ShopError",
    "buy_price",
    "closing_soon_on",
    "format_vs_base_text",
    "is_open",
    "is_sold_out",
    "leave_dates",
    "leave_notice",
    "leaves_street_on",
    "open_shops",
    "ordered_shops",
    "percent_price",
    "sell_price",
    "set_street_order",
    "set_street_layout",
    "shop_sort_key",
    "sold_out_shop_ids",
    "get_healing_potion_stock",
    "has_healing_potions",
    # New junk selling service
    "build_junk_rows",
    "execute_sell_junk",
    "parse_sell_form",
]
