"""Template filters for item weight display.

Usage::

    {% load weights %}
    {{ item.weight_hundredth_lb|weight_display }}
    {{ item.weight_hundredth_lb|weight_display:2 }}
    {{ item|weight_total:qty|weight_display:2 }}
    {{ item|item_weight_display }}
"""

from django import template

from items.weights import format_item_weight, format_weight, item_weight_exact, item_weight_total

register = template.Library()


@register.filter
def weight_display(hundredths, precision=1):
    """Format weight in hundredths of a pound for display.

    Args:
        hundredths: Weight in hundredths of a pound, or None.
        precision: Decimal places (default 1, use 2 for stacked totals).

    Returns:
        Formatted string like "1.3 lb" or "not listed".
    """
    return format_weight(hundredths, precision)


@register.filter
def weight_total(item, qty):
    """Calculate total weight for a quantity of an item.

    Args:
        item: An Item instance.
        qty: Number of units.

    Returns:
        Total weight in hundredths of a pound, or None if item has no weight.
        A positive weight that rounds to 0 is returned as the exact Fraction
        so it formats as "<0.01 lb" instead of "0 lb".
    """
    total = item_weight_total(item, qty)
    if total is None:
        return None
    exact = item_weight_exact(item, qty)
    if exact is not None and exact > 0 and total == 0:
        return exact
    return total


@register.filter
def item_weight_display(item, precision=1):
    """Format an item's weight for display (handles weight_units).

    Args:
        item: An Item instance.
        precision: Decimal places for the weight value (default 1).

    Returns:
        Formatted string like "2 lb per 1,000 ball bearings" or "1.3 lb" or "not listed".
    """
    return format_item_weight(item, precision)
