from django import template
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from items.services import StackedPricingService
from items.stacked import count_unit
from items.values import format_item_value
from ledger.coins import UNIT_NAMES, coin_items, format_coins

register = template.Library()


def _unit_html(unit):
    """A coin unit that says its full name on hover or tap, and to screen readers (U986)."""
    name = UNIT_NAMES[unit]
    return format_html(
        '<abbr class="wm-coin-unit" title="{}" data-wm-tooltip>'
        '<span aria-hidden="true">{}</span><span class="visually-hidden">{}</span></abbr>',
        name,
        unit,
        name,
    )


@register.filter(name="coin_unit")
def coin_unit(value):
    """Render one coin unit such as "gp" with its full name. Other text stays plain."""
    if isinstance(value, str) and value in UNIT_NAMES:
        return _unit_html(value)
    return value


@register.filter(name="coins")
def coins(value):
    if value is None or value == "":
        return ""
    html = format_html_join(
        " ",
        '<span class="coin coin-{}">{} {}</span>',
        ((u, f"{n:,}", _unit_html(u)) for n, u in coin_items(value)),
    )
    return format_html("-{}", html) if value < 0 else html


@register.filter(name="coins_text")
def coins_text(value):
    return format_coins(value)


@register.filter(name="coin_parts_json")
def coin_parts_json(value):
    """Compact JSON of coin parts for the data-wm-coin-parts attribute.

    Returns e.g. ``[["gp",537],["sp",3],["cp",1]]``, unit first.
    """
    import json

    parts = coin_items(value)
    # coin_items returns (amount, unit); swap to [unit, amount] for the data attribute
    swapped = [[u, n] for n, u in parts]
    return mark_safe(json.dumps(swapped)) if swapped else mark_safe("[]")


@register.filter
def signed_units(line):
    """Signed quantity text for a ledger line, quantity part only.

    Stacked items: "+40 ft", "+5 sheets" (units plus plural unit name, left out
    when the item name holds it; the template adds the item
    name via _item_name so it is not repeated). Normal items: "+3".
    """
    if line.item is None or not line.item.is_stacked:
        return f"{line.quantity:+d}"
    sign = "+" if line.quantity > 0 else "-"
    n = abs(line.quantity)
    unit = count_unit(line.item, n)
    return f"{sign}{n} {unit}" if unit else f"{sign}{n}"


@register.filter(name="downtime_reward_text")
def downtime_reward_text(entry):
    """Plain text of what a ledger entry granted, read from its stored lines."""
    parts = []
    for line in entry.lines.all():
        if line.coins:
            parts.append(f"{'+' if line.coins > 0 else ''}{format_coins(line.coins)}")
        if line.item_id and line.quantity:
            if line.item.is_stacked:
                sign = "+" if line.quantity > 0 else "-"
                parts.append(
                    f"{sign}{StackedPricingService.unit_label(line.item, abs(line.quantity))}"
                )
            else:
                parts.append(f"{'+' if line.quantity > 0 else ''}{line.quantity} {line.item.name}")
    return ", ".join(parts)


@register.filter(name="item_value")
def item_value(item):
    """Format an item's value for display."""
    return format_item_value(item)
