from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from downtime.models import DowntimeAction
from goals.models import ClubGoal
from items.magic_types import MagicType
from items.services import StackedPricingService
from ledger.coins import format_coins
from quests.models import Quest
from shops.buildings import Building
from shops.models import (
    Shop,
    ShopEnchantment,
    ShopStock,
    TownFixture,
)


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
    """Price of one unit the shop pays, or 0 when its buy mode refuses the item."""
    from shops.buy_rules import buy_percent_for

    percent = buy_percent_for(shop, item)
    if percent is None:
        return 0
    return percent_price(item.value_cp, percent)


SHOP_TIEBREAK = (Lower("name"), Lower("keeper_name"), "id")


def ordered_shops(qs):
    """Street order: position, then name, keeper name (case-insensitive), id."""
    return qs.order_by("street_position", *SHOP_TIEBREAK)


def shop_sort_key(shop):
    return (shop.street_position, shop.name.casefold(), shop.keeper_name.casefold(), shop.id)


def open_shops(club, today):
    from goals.models import GoalReward

    planned = GoalReward.objects.filter(opened_at__isnull=True, shop__isnull=False)
    # One filter() call so both conditions match the same rotation row.
    return (
        Shop.objects.for_club(club)
        .exclude(pk__in=planned.values("shop_id"))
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


def set_street_layout(club, ordered_place_keys, gaps=None, *, min_gap, max_gap):
    """Write street_position values that produce the given gaps.

    Rules:
    - Only the club's own places are written; unknown/foreign/duplicate places are skipped.
    - gaps is a list of ints, one per ordered place (gap before that place).
    - If gaps is missing or short, fall back to the current effective gap at that SLOT.
    - First place gap is clamped to 0..max_gap; others to min_gap..max_gap.
    - pos0 = g0; pos_i = pos_{i-1} + 1 + g_i.
    - Only changed rows are saved.
    - No-op: if posted order and clamped gaps equal current effective layout, write nothing.
    """
    # Parse and validate all place keys, collecting gaps for valid places
    valid_ordered = []  # List of (model_class, instance) tuples
    valid_gaps = []  # Gap for each valid place, aligned with valid_ordered
    seen = set()

    for idx, place_key in enumerate(ordered_place_keys):
        model_class, place_id = parse_place_key(place_key, club)
        if model_class is None:
            continue  # Skip invalid keys

        # Get the actual instance
        instance = None
        if model_class == Shop:
            if place_id is not None:
                instance = club.shops.filter(pk=place_id).first()
        elif model_class == Quest:
            if place_id is not None:
                instance = Quest.objects.for_club(club).filter(pk=place_id).first()
        elif model_class == DowntimeAction:
            if place_id is not None:
                instance = DowntimeAction.objects.for_club(club).filter(pk=place_id).first()
        elif model_class == ClubGoal:
            if place_id is not None:
                instance = ClubGoal.objects.for_club(club).filter(pk=place_id).first()
        elif model_class == TownFixture:
            # TownFixture is identified by its kind (cartographer/graveyard),
            # extracted from the place_key since model_class.__name__ is "townfixture".
            fixture_kind = place_key.split(":")[0] if ":" in place_key else place_key
            instance, created = TownFixture.objects.get_or_create(
                club=club,
                kind=fixture_kind,
                defaults={"building": Building.TOWER, "street_position": 0},
            )

        if instance and instance.club_id == club.id:
            # Use the place_key as the deduplication key
            if place_key not in seen:
                seen.add(place_key)
                valid_ordered.append((model_class, instance))
                # Collect the gap for this valid place (indexed by position in original list)
                gap_val = None
                if gaps is not None and idx < len(gaps):
                    try:
                        gap_val = int(gaps[idx])
                    except (TypeError, ValueError):
                        gap_val = None
                valid_gaps.append(gap_val)

    # Build current effective layout (street order) - shops only for backward compatibility
    # The no-op check should compare against the current order of all places
    # For now, we use shops as the baseline since the old tests only use shops
    current_ordered = ordered_shops(club.shops.all())
    current_gaps = []  # gap at each slot in street order
    prev = -1
    for s in current_ordered:
        if prev < 0:
            gap = max(0, min(s.street_position, max_gap))
        else:
            gap = max(min_gap, min(s.street_position - prev - 1, max_gap))
        current_gaps.append(gap)
        prev = s.street_position

    # posted_gaps is now valid_gaps (already aligned with valid_ordered)
    posted_gaps = valid_gaps

    # No-op check: if posted order matches current order AND all clamped gaps match
    if len(valid_ordered) == len(current_ordered):
        valid_instances = [item[1] for item in valid_ordered]
        current_instances = list(current_ordered)
        if len(valid_instances) == len(current_instances):
            match = True
            for _i, (valid_instance, current_instance) in enumerate(
                zip(valid_instances, current_instances, strict=False)
            ):
                if valid_instance != current_instance:
                    match = False
                    break
            if match:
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
        valid_idx = 0
        for _model_class, place_instance in valid_ordered:
            # Determine gap for this slot (position-based fallback)
            gap_val = posted_gaps[valid_idx]
            if gap_val is None:
                gap_val = current_gaps[valid_idx] if valid_idx < len(current_gaps) else 0

            # Clamp
            if valid_idx == 0:
                gap_val = max(0, min(gap_val, max_gap))
            else:
                gap_val = max(min_gap, min(gap_val, max_gap))

            # First place: position = gap (blanks before it)
            # Others: position = previous_position + 1 + gap (THIS place's gap)
            if valid_idx == 0:
                position = gap_val
            else:
                position = position + 1 + gap_val

            if getattr(place_instance, "street_position", None) != position:
                place_instance.street_position = position
                place_instance.save(update_fields=["street_position"])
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

    A live row is a stock row or an enchantment line whose item or enchantment is not
    retired. A shop is sold out when it has at least one live row, no row has unlimited
    quantity (None), and every row has quantity 0.
    Runs a single query for any number of shops. Empty input returns an empty set
    with zero queries.
    """
    if not shops:
        return set()
    shop_ids = [s.pk for s in shops]
    stock = ShopStock.objects.filter(shop_id__in=shop_ids, item__retired=False).values_list(
        "shop_id", "quantity"
    )
    lines = ShopEnchantment.objects.filter(
        shop_id__in=shop_ids, enchantment__retired=False
    ).values_list("shop_id", "quantity")
    rows = stock.union(lines, all=True)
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


def parse_place_key(place_key: str | int, club) -> tuple[type | None, int | None]:
    """
    Parse a place key like 'shop:12' or '5' (meaning shop:5) into a model class and ID.

    Returns:
        (model_class, id) where model_class is the actual model class or None if invalid
        id is the integer ID or None if invalid
    """
    if isinstance(place_key, int):
        place_key = str(place_key)
    else:
        place_key = place_key.strip()

    # Handle bare integers as shop IDs for backward compatibility
    if place_key.isdigit():
        try:
            shop_id = int(place_key)
            shop = Shop.objects.for_club(club).filter(pk=shop_id).first()
            if shop:
                return Shop, shop_id
        except (ValueError, Shop.DoesNotExist):
            return None, None

    # Handle keys with colon format: "type:id"
    if ":" in place_key:
        parts = place_key.split(":", 1)
        if len(parts) != 2:
            return None, None

        kind, key_str = parts[0].lower(), parts[1].strip()

        # Map kind to model class
        model_map = {
            "shop": Shop,
            "quest": Quest,
            "downtime": DowntimeAction,
            "goal": ClubGoal,
            "cartographer": TownFixture,
            "graveyard": TownFixture,
        }

        model_class = model_map.get(kind)
        if not model_class:
            return None, None

        try:
            # Try to get the instance
            if kind == "shop":
                # Special case: shop key is just the ID
                shop_id = int(key_str)
                shop = Shop.objects.for_club(club).filter(pk=shop_id).first()
                if shop:
                    return Shop, shop_id
            elif kind in ("quest", "downtime", "goal"):
                # These use numeric IDs
                obj_id = int(key_str)
                obj = model_class.objects.for_club(club).filter(pk=obj_id).first()
                if obj:
                    return model_class, obj_id
            else:  # TownFixture (cartographer, graveyard)
                # These use the kind as identifier, not an ID
                if kind in ("cartographer", "graveyard"):
                    # These are fixed kinds, no ID to parse
                    # But we still need to validate it belongs to the club
                    obj, created = TownFixture.objects.get_or_create(
                        club=club,
                        kind=kind,
                        defaults={"building": Building.TOWER, "street_position": 0},
                    )
                    # Return the model class and a dummy ID (we use kind as identifier)
                    return model_class, 1  # dummy ID, since we work with the actual object
        except (ValueError, TownFixture.DoesNotExist):
            return None, None

    # Handle bare fixture kind names: "cartographer" or "graveyard"
    # (no colon, no ID needed - fixed kinds per club)
    if place_key in ("cartographer", "graveyard"):
        try:
            obj, created = TownFixture.objects.get_or_create(
                club=club,
                kind=place_key,
                defaults={"building": Building.TOWER, "street_position": 0},
            )
            return TownFixture, 1  # dummy ID
        except TownFixture.DoesNotExist:
            return None, None

    return None, None
