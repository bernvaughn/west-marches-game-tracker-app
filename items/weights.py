"""Weight formatting and calculation helpers for items.

Pure functions: no Django imports, no database access, integer math only.

Weight is stored as hundredths of a pound (integer) to avoid float issues.
None means "not listed", never zero.

Decisions made without the owner, recorded here so slice owners can rely on them:

- Blank weight displays as "not listed" and is never treated as zero.
- For stacked items the weight is per unit and totals scale with units.
- Weight displays with one decimal place (two for stacked sub-unit items).
- Weight never blocks a buy, sale, award, or opening.
- `weight_hundredth_lb` is the weight of `weight_units` units (default 1).
  Per-unit weight is `weight_hundredth_lb / weight_units`.
  Total weight for N units: `weight_hundredth_lb * N / weight_units`.
  Exact math uses `Fraction`; rounding happens once at the end.
- `format_weight` takes int or `Fraction`. A positive weight that rounds to 0
  at the asked precision shows 2 decimals, and below 0.01 shows "<0.01 lb".
  Zero stays "0 lb". Applies to every caller.
"""

from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction


def _weight_fraction(item, units: int) -> Fraction | None:
    """Exact weight of ``units`` units as a Fraction of hundredths of a pound.

    Returns None if the item has no weight listed.
    """
    if item.weight_hundredth_lb is None:
        return None
    # weight_hundredth_lb is the weight of weight_units units.
    # For `units` units: weight_hundredth_lb * units / weight_units
    return Fraction(item.weight_hundredth_lb * units, item.weight_units or 1)


def item_weight_exact(item, units: int) -> Fraction | None:
    """Calculate exact weight in hundredths of a pound for a quantity of an item.

    Args:
        item: An Item instance (must have weight_hundredth_lb, weight_units, is_stacked fields).
        units: Number of units.

    Returns:
        Exact weight as a Fraction of hundredths of a pound, or None if item has no weight.
    """
    if item.weight_hundredth_lb is None:
        return None
    if item.is_stacked:
        return _weight_fraction(item, units)
    # Non-stacked items: weight is per item, multiply by units owned
    return Fraction(item.weight_hundredth_lb * units, 1)


def round_hundredths(frac: Fraction | None) -> int | None:
    """Round a Fraction of hundredths to the nearest integer hundredth (half-up).

    Returns None if frac is None.
    """
    if frac is None:
        return None
    # Convert to Decimal for proper rounding
    d = Decimal(frac.numerator) / Decimal(frac.denominator)
    quantizer = Decimal(1)
    rounded = d.quantize(quantizer, rounding=ROUND_HALF_UP)
    return int(rounded)


def item_weight_total(item, units: int) -> int | None:
    """Calculate total weight in hundredths for a quantity of an item.

    Rounds once at the end (half-up).

    Stacked items scale with units. Non-stacked items show the per-item
    weight (units ignored), matching the value column which also shows
    per-item.

    Args:
        item: An Item instance.
        units: Number of units.

    Returns:
        Total weight in hundredths of a pound (rounded), or None if item has no weight.
    """
    if item.weight_hundredth_lb is None:
        return None
    if item.is_stacked:
        exact = _weight_fraction(item, units)
    else:
        # Non-stacked: per-item weight, units ignored.
        exact = Fraction(item.weight_hundredth_lb, 1)
    return round_hundredths(exact)


def weight_per_unit_key(item) -> Fraction | None:
    """Exact per-unit weight as a Fraction of hundredths of a pound, for sorting.

    Returns None if the item has no weight listed.
    """
    if item.weight_hundredth_lb is None:
        return None
    return Fraction(item.weight_hundredth_lb, item.weight_units or 1)


def format_weight(hundredths: int | Fraction | None, precision: int = 1) -> str:
    """Format weight in hundredths of a pound as a string.

    Args:
        hundredths: Weight in hundredths of a pound (int or Fraction), or None for "not listed".
        precision: Number of decimal places (default 1, use 2 for stacked totals).

    Returns:
        Formatted string like "1.3 lb", "<0.01 lb", "0 lb", or "not listed".
        A positive weight that rounds to 0 at the asked precision shows 2 decimals,
        and below 0.01 shows "<0.01 lb". Zero stays "0 lb".
    """
    if hundredths is None:
        return "not listed"
    # Convert to Decimal for proper rounding
    if isinstance(hundredths, Fraction):
        pounds = Decimal(hundredths.numerator) / Decimal(hundredths.denominator) / Decimal(100)
    else:
        pounds = Decimal(hundredths) / Decimal(100)
    quantizer = Decimal(10) ** -precision
    rounded = pounds.quantize(quantizer, rounding=ROUND_HALF_UP)

    # Check if positive but rounds to 0 at this precision
    if rounded == 0 and pounds > 0:
        if precision >= 2:
            return "<0.01 lb"
        # Show 2 decimals to reveal the non-zero weight
        quantizer2 = Decimal("0.01")
        rounded2 = pounds.quantize(quantizer2, rounding=ROUND_HALF_UP)
        if rounded2 == 0:
            return "<0.01 lb"
        number_str = f"{rounded2:.2f}"
        return f"{number_str} lb"

    if rounded == 0:
        return "0 lb"

    # Format number with fixed precision, then trim trailing zeros
    number_str = f"{rounded:.{precision}f}"
    if "." in number_str:
        integer_part, decimal_part = number_str.split(".")
        decimal_part = decimal_part.rstrip("0")
        if not decimal_part:
            decimal_part = "0"
        number_str = f"{integer_part}.{decimal_part}"
    return f"{number_str} lb"


def format_item_weight(item, precision: int = 1) -> str:
    """Format an item's weight for display.

    For stacked items, shows "X lb per N unit_name" (the bundle rate).
    For non-stacked items, shows the per-item weight.
    """
    if item.weight_hundredth_lb is None:
        return "not listed"

    if item.is_stacked:
        # Show "weight lb per weight_units unit_name" for the bundle rate
        weight_lb = format_weight(item.weight_hundredth_lb, precision=2)
        unit_name = item.unit_name or "unit"
        if item.weight_units == 1:
            # Per-unit display when weight_units is 1
            return f"{weight_lb} per {unit_name}"
        # Simple plural: add 's' when weight_units != 1 and name is longer than 3 chars
        if item.weight_units != 1 and len(unit_name) > 3:
            unit_name_plural = unit_name + "s"
        else:
            unit_name_plural = unit_name
        return f"{weight_lb} per {item.weight_units:,} {unit_name_plural}"

    # Non-stacked items
    return format_weight(item.weight_hundredth_lb, precision)
