from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from items.magic_types import MagicType
from items.services import StackedPricingService
from ledger.coins import format_coins
from shops.models import Shop, ShopStock


def percent_price(value_cp, percent):
    """Round down. A non-zero value costs at least 1 cp."""
    price = value_cp * percent // 100
    if value_cp > 0:
        return max(price, 1)
    return price


def sell_price(stock):
    """Price of ONE bundle for this stock line.

    Stacked items use bundle_price (ceil, no 1 cp minimum).
    Non-stacked items keep percent_price exactly as before (floor, 1 cp min).
    """
    percent = stock.sell_percent if stock.sell_percent is not None else stock.shop.sell_percent
    if stock.item.is_stacked:
        return StackedPricingService.bundle_price(stock.item, stock.bundle_units, percent)
    return percent_price(stock.item.value_cp, percent)


def format_vs_base_text(vs_base_cp):
    """Format the price difference vs base value as '0 gp', '+0.5 gp', '-0.5 gp'."""
    gp = vs_base_cp / 100
    if gp == 0:
        return "0 gp"
    sign = "+" if gp > 0 else "-"
    return f"{sign}{abs(gp):g} gp"


def buy_price(shop, item):
    stock = ShopStock.objects.filter(shop=shop, item=item).order_by("bundle_units").first()
    if stock is not None and stock.buy_percent is not None:
        percent = stock.buy_percent
    else:
        percent = shop.buy_percent
    return percent_price(item.value_cp, percent)


SHOP_TIEBREAK = (Lower("name"), Lower("keeper_name"), "id")


def ordered_shops(qs):
    """Street order: position, then name, keeper name (case-insensitive), id."""
    return qs.order_by("street_position", *SHOP_TIEBREAK)


def shop_sort_key(shop):
    return (shop.street_position, shop.name.casefold(), shop.keeper_name.casefold(), shop.id)


def open_shops(club, today):
    # One filter() call so both conditions match the same rotation row.
    return (
        Shop.objects.for_club(club)
        .filter(
            Q(rotations__open_date__lte=today)
            & (Q(rotations__close_date__isnull=True) | Q(rotations__close_date__gte=today))
        )
        .distinct()
    )


def is_open(shop, today):
    """True when the shop is in a rotation open on `today`. Agrees with `open_shops`."""
    return open_shops(shop.club, today).filter(pk=shop.pk).exists()


def get_healing_potion_stock(club, date=None):
    """Return ShopStock queryset for healing potions in open shops with qty > 0."""
    date = date or timezone.localdate()
    open_shop_qs = open_shops(club, date)
    if not open_shop_qs.exists():
        return ShopStock.objects.none()
    return (
        ShopStock.objects.filter(
            shop__in=open_shop_qs,
            item__magic_type=MagicType.POTION,
            quantity__gt=0,
        )
        .select_related("shop", "item")
        .order_by("shop__street_position", "shop__name", "item__name")
    )


def has_healing_potions(club, date=None):
    """Quick boolean check for any healing potion availability."""
    return get_healing_potion_stock(club, date).exists()


def set_street_order(club, ordered_shop_ids):
    """Reindex street_position for club's shops in the given order.

    Only shops that belong to club are written, so another club's shops
    can never be reordered through this call. Shops missing from the list
    keep their current position.
    """
    set_street_layout(club, ordered_shop_ids, gaps=None, min_gap=0, max_gap=0)


def set_street_layout(club, ordered_shop_ids, gaps=None, *, min_gap, max_gap):
    """Write street_position values that produce the given gaps.

    Rules:
    - Only the club's own shops are written; unknown/foreign/duplicate ids are skipped.
    - gaps is a list of ints, one per ordered shop (gap before that shop).
    - If gaps is missing or short, fall back to the current effective gap at that SLOT.
    - First shop gap is clamped to 0..max_gap; others to min_gap..max_gap.
    - pos0 = g0; pos_i = pos_{i-1} + 1 + g_i.
    - Only changed rows are saved.
    - No-op: if posted order and clamped gaps equal current effective layout, write nothing.
    """
    # Map of shop_id -> Shop for this club
    club_shops = {str(shop.pk): shop for shop in club.shops.all()}

    # Build valid ordered list (de-duplicated, club-scoped)
    valid_ordered = []
    seen = set()
    for shop_id in ordered_shop_ids:
        shop_id_str = str(shop_id)
        if shop_id_str not in club_shops or shop_id_str in seen:
            continue
        seen.add(shop_id_str)
        valid_ordered.append(shop_id_str)

    # Build current effective layout (street order)
    current_ordered = ordered_shops(club.shops.all())
    current_ordered_ids = [str(s.pk) for s in current_ordered]
    current_gaps = []  # gap at each slot in street order
    prev = -1
    for s in current_ordered:
        if prev < 0:
            gap = max(0, min(s.street_position, max_gap))
        else:
            gap = max(min_gap, min(s.street_position - prev - 1, max_gap))
        current_gaps.append(gap)
        prev = s.street_position

    # Build posted gaps aligned with valid_ordered by position index
    posted_gaps = []
    for idx in range(len(valid_ordered)):
        if gaps is not None and idx < len(gaps):
            try:
                posted_gaps.append(int(gaps[idx]))
            except (TypeError, ValueError):
                posted_gaps.append(None)
        else:
            posted_gaps.append(None)

    # No-op check: posted order matches current order AND all clamped gaps match
    if valid_ordered == current_ordered_ids:
        all_match = True
        for idx in range(len(valid_ordered)):
            gap = posted_gaps[idx]
            if gap is None:
                gap = current_gaps[idx]
            if idx == 0:
                gap = max(0, min(gap, max_gap))
            else:
                gap = max(min_gap, min(gap, max_gap))
            if gap != current_gaps[idx]:
                all_match = False
                break
        if all_match:
            return

    with transaction.atomic():
        position = 0
        valid_idx = 0  # Index among valid (non-skipped) shops
        for shop_id_str in valid_ordered:
            shop = club_shops.get(shop_id_str)
            if shop is None:
                continue

            # Determine gap for this slot (position-based fallback)
            gap = posted_gaps[valid_idx]
            if gap is None:
                gap = current_gaps[valid_idx] if valid_idx < len(current_gaps) else 0

            # Clamp
            if valid_idx == 0:
                gap = max(0, min(gap, max_gap))
            else:
                gap = max(min_gap, min(gap, max_gap))

            # First shop: position = gap (blanks before it)
            # Others: position = previous_position + 1 + gap (THIS shop's gap)
            if valid_idx == 0:
                position = gap
            else:
                position = position + 1 + gap

            if shop.street_position != position:
                shop.street_position = position
                shop.save(update_fields=["street_position"])
            valid_idx += 1


CLOSING_SOON_DAYS = 3


def leave_dates(shops, today=None):
    """Return {shop.pk: date | None} for when each shop leaves the street.

    A shop leaves on the latest close_date among its open rotations.
    If any open rotation has no close_date, the shop never leaves (None).
    Shops not in any open rotation get None.
    """
    if today is None:
        today = timezone.localdate()
    if not shops:
        return {}
    shop_ids = [s.pk for s in shops]
    # One query on the through model: shop_id, rotation__close_date
    rows = Shop.rotations.through.objects.filter(
        Q(shop_id__in=shop_ids)
        & Q(rotation__open_date__lte=today)
        & (Q(rotation__close_date__isnull=True) | Q(rotation__close_date__gte=today))
    ).values_list("shop_id", "rotation__close_date")
    # Group by shop: any None -> None; else max close_date
    by_shop = defaultdict(list)
    for shop_id, close_date in rows:
        by_shop[shop_id].append(close_date)
    result = {}
    for shop_id in shop_ids:
        dates = by_shop.get(shop_id)
        if not dates:
            result[shop_id] = None
        elif any(d is None for d in dates):
            result[shop_id] = None
        else:
            result[shop_id] = max(dates)
    return result


def leaves_street_on(shop, today=None):
    """Return the date this shop leaves the street, or None."""
    return leave_dates([shop], today).get(shop.pk)


def closing_soon_on(leaves_on, today=None):
    """Return leaves_on when today <= leaves_on <= today + 3 days, else None."""
    if today is None:
        today = timezone.localdate()
    if leaves_on is None:
        return None
    if today <= leaves_on <= today + timedelta(days=CLOSING_SOON_DAYS):
        return leaves_on
    return None


@dataclass(frozen=True)
class LeaveNotice:
    """What to show for a shop's leave date."""

    date: date
    date_text: str
    days_left: int
    closing_soon: bool
    label: str


def leave_notice(leaves_on, today=None):
    """Return a LeaveNotice for a shop leaving on `leaves_on`, or None.

    Returns None when `leaves_on` is None or before today. The leave date
    counts as an open day, so days_left = (leaves_on - today).days + 1.
    `closing_soon` reuses closing_soon_on (the 3-day rule) and is not
    copied here. The year is shown only when it differs from today's.
    """
    if today is None:
        today = timezone.localdate()
    if leaves_on is None or leaves_on < today:
        return None
    days_left = (leaves_on - today).days + 1
    closing_soon = closing_soon_on(leaves_on, today) is not None
    date_text = f"{leaves_on.day} {leaves_on:%b}"
    if leaves_on.year != today.year:
        date_text = f"{date_text} {leaves_on.year}"
    if closing_soon:
        label = "Last day" if days_left == 1 else f"{days_left} days left"
    else:
        label = f"Open until {date_text}"
    return LeaveNotice(
        date=leaves_on,
        date_text=date_text,
        days_left=days_left,
        closing_soon=closing_soon,
        label=label,
    )


def is_sold_out(quantities):
    """Return True when the shop has at least one live row, no quantity is None,
    and every quantity is 0.

    A live row means the item is not retired (filtered before calling).
    None means unlimited stock, so any None makes the shop not sold out.
    An empty list means no live rows, so the shop is not sold out.
    """
    quantities = list(quantities)
    return bool(quantities) and all(q == 0 for q in quantities)


def sold_out_shop_ids(shops):
    """Return the set of shop ids that are sold out.

    A shop is sold out when it has at least one live (non-retired) row,
    no row has unlimited quantity (None), and every row has quantity 0.
    Runs a single query for any number of shops. Empty input returns an empty set
    with zero queries.
    """
    if not shops:
        return set()
    shop_ids = [s.pk for s in shops]
    rows = ShopStock.objects.filter(shop_id__in=shop_ids, item__retired=False).values_list(
        "shop_id", "quantity"
    )
    by_shop = defaultdict(list)
    for shop_id, quantity in rows:
        by_shop[shop_id].append(quantity)
    return {shop_id for shop_id, qs in by_shop.items() if is_sold_out(qs)}


class ShopError(Exception):
    default_message = "The shop cannot do that."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class ShopClosed(ShopError):
    default_message = "This shop is closed."


class NotStocked(ShopError):
    default_message = "This item is not in stock."


class AlreadySold(ShopError):
    default_message = "Already sold: someone bought the last one."


class PriceChanged(ShopError):
    """The item's price changed since the player was shown it."""

    def __init__(self, expected=None, current=None):
        self.expected = expected
        self.current = current
        if expected is not None and current is not None:
            message = f"The price changed from {format_coins(expected)} to {format_coins(current)}."
        else:
            message = "The price changed."
        super().__init__(message)
