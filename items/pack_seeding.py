"""Service for seeding pack containers.

Extracted from the seed_pack_containers management command so it can be
called programmatically during default starting equipment seeding.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.db import transaction

from accounts.models import Club
from items.containers import validate_container_config
from items.models import ContainerSlot, ContainerSlotOption, Item
from items.seed_names import MAP_CASE, SCROLL_CASE
from items.seed_weights import STARTING_EQUIPMENT_WEIGHTS
from shops.gear import GENERAL_STORE_GEAR
from shops.seeding import _get_or_create_gear_item

GEAR_BY_NAME = {gear.name.lower(): gear for gear in GENERAL_STORE_GEAR}

# Pack definitions: pack name -> list of slots.
# A slot is either:
#   - a fixed option tuple (name, qty_min, qty_max, value_cp, symbol), or
#   - a list of such tuples (one slot with multiple options, weight 1 each, chance 100).
# All slots: chance 100, unknown=False.
PACKS = {
    "Burglar's Pack": [
        ("Backpack", 1, 1, 200, "🎒"),
        ("Ball Bearings", 1000, 1000, 100, "⚪"),
        ("Bell", 1, 1, 100, "🔔"),
        ("Candle", 10, 10, 1, "🕯️"),
        ("Crowbar", 1, 1, 200, "🔨"),
        ("Lantern, Hooded", 1, 1, 500, "🏮"),
        ("Oil (flask)", 7, 7, 10, "🛢️"),
        ("Ration", 5, 5, 50, "🍞"),
        ("Rope", 1, 1, 100, "🪢"),
        ("Tinderbox", 1, 1, 50, "🔥"),
        ("Waterskin", 1, 1, 20, "💧"),
    ],
    "Diplomat's Pack": [
        ("Chest", 1, 1, 500, "🧰"),
        [
            (MAP_CASE, 1, 1, 100, "🗺️"),
            (SCROLL_CASE, 1, 1, 100, "📜"),
        ],
        [
            (MAP_CASE, 1, 1, 100, "🗺️"),
            (SCROLL_CASE, 1, 1, 100, "📜"),
        ],
        ("Fine Clothes", 1, 1, 1500, "👔"),
        ("Ink (1 oz)", 1, 1, 1000, "🖋️"),
        ("Ink Pen", 5, 5, 2, "🖋️"),
        ("Lamp", 1, 1, 50, "🪔"),
        ("Oil (flask)", 4, 4, 10, "🛢️"),
        ("Paper (one sheet)", 5, 5, 20, "📄"),
        ("Parchment (one sheet)", 5, 5, 10, "📜"),
        ("Perfume (vial)", 1, 1, 500, "🧴"),
        ("Tinderbox", 1, 1, 50, "🔥"),
    ],
    "Dungeoneer's Pack": [
        ("Backpack", 1, 1, 200, "🎒"),
        ("Caltrops", 20, 20, 100, "📌"),
        ("Crowbar", 1, 1, 200, "🔨"),
        ("Oil (flask)", 2, 2, 10, "🛢️"),
        ("Ration", 10, 10, 50, "🍞"),
        ("Rope", 1, 1, 100, "🪢"),
        ("Tinderbox", 1, 1, 50, "🔥"),
        ("Torch", 10, 10, 1, "🔦"),
        ("Waterskin", 1, 1, 20, "💧"),
    ],
    "Entertainer's Pack": [
        ("Backpack", 1, 1, 200, "🎒"),
        ("Bedroll", 1, 1, 100, "🛌"),
        ("Bell", 1, 1, 100, "🔔"),
        ("Lantern, Bullseye", 1, 1, 1000, "🔦"),
        ("Costume", 3, 3, 500, "🎭"),
        ("Mirror", 1, 1, 500, "🪞"),
        ("Oil (flask)", 8, 8, 10, "🛢️"),
        ("Ration", 9, 9, 50, "🍞"),
        ("Tinderbox", 1, 1, 50, "🔥"),
        ("Waterskin", 1, 1, 20, "💧"),
    ],
    "Explorer's Pack": [
        ("Backpack", 1, 1, 200, "🎒"),
        ("Bedroll", 1, 1, 100, "🛌"),
        ("Oil (flask)", 2, 2, 10, "🛢️"),
        ("Ration", 10, 10, 50, "🍞"),
        ("Rope", 1, 1, 100, "🪢"),
        ("Tinderbox", 1, 1, 50, "🔥"),
        ("Torch", 10, 10, 1, "🔦"),
        ("Waterskin", 1, 1, 20, "💧"),
    ],
    "Priest's Pack": [
        ("Backpack", 1, 1, 200, "🎒"),
        ("Blanket", 1, 1, 50, "🛌"),
        ("Holy Water", 1, 1, 2500, "💧"),
        ("Lamp", 1, 1, 50, "🪔"),
        ("Ration", 7, 7, 50, "🍞"),
        ("Robe", 1, 1, 100, "👘"),
        ("Tinderbox", 1, 1, 50, "🔥"),
    ],
    "Scholar's Pack": [
        ("Backpack", 1, 1, 200, "🎒"),
        ("Book", 1, 1, 2500, "📖"),
        ("Ink (1 oz)", 1, 1, 1000, "🖋️"),
        ("Ink Pen", 1, 1, 2, "🖋️"),
        ("Lamp", 1, 1, 50, "🪔"),
        ("Oil (flask)", 10, 10, 10, "🛢️"),
        ("Parchment (one sheet)", 10, 10, 10, "📜"),
        ("Tinderbox", 1, 1, 50, "🔥"),
    ],
}


class PackSeedingError(Exception):
    """Raised when pack seeding fails."""


@dataclass
class PackSeedSummary:
    """Summary of a pack seeding operation."""

    configured: int = 0
    skipped_not_in_catalogue: int = 0
    skipped_already_configured: int = 0


def _get_pack_item(club: Club, pack_name: str) -> Item | None:
    """Get pack item by name (case-insensitive), preferring non-retired."""
    return Item.objects.filter(club=club, name__iexact=pack_name).order_by("retired", "pk").first()


def _get_or_create_content_item(
    club: Club,
    content_name: str,
    value_cp: int,
    symbol: str,
    coin_range: dict | None = None,
) -> tuple[Item, bool]:
    """Get or create a content item (case-insensitive match).

    Returns (item, created).
    If ``coin_range`` is given, it should contain coin range fields
    (coins_min_cp, coins_max_cp, coins_round_cp) and the item is created
    as a container with that range.
    """
    existing = (
        Item.objects.filter(club=club, name__iexact=content_name).order_by("retired", "pk").first()
    )
    if existing:
        return existing, False

    gear = GEAR_BY_NAME.get(content_name.lower())
    if gear is not None and not coin_range:
        # Make the item the way the General Store does, so a stacked item stays
        # stacked and the General Store later finds it instead of adding a twin.
        weight_lb = STARTING_EQUIPMENT_WEIGHTS.get(gear.name, gear.weight_lb)
        item, created = _get_or_create_gear_item(
            club,
            gear.name,
            gear.value_cp,
            gear.icon,
            gear.unit_name,
            gear.value_units,
            gear.description,
            weight_lb=gear.weight_lb if gear.unit_name else weight_lb,
            weight_units=gear.weight_units,
        )
        if item is not None:
            return item, created

    has_coin_range = bool(coin_range)
    item = Item.objects.create(
        club=club,
        name=content_name,
        value_cp=value_cp,
        symbol=symbol,
        retired=False,
        is_container=has_coin_range,
        weight_hundredth_lb=_content_item_weight(content_name),
        **(coin_range or {}),
    )
    return item, True


def _content_item_weight(content_name: str) -> int | None:
    """Return the SRD weight (hundredths of a lb) for a pack-content item, or None."""
    weight_lb = STARTING_EQUIPMENT_WEIGHTS.get(content_name)
    if weight_lb is None:
        return None
    return round(weight_lb * 100)


def _noop(_message: str) -> None:
    pass


def slot_options(slot) -> list[tuple]:
    """Return the list of option tuples for a slot.

    A slot is either a fixed option tuple or a list of option tuples.
    """
    if isinstance(slot, list):
        return list(slot)
    return [slot]


def build_pack_slots(
    club: Club, pack: Item, contents: list, log: Callable[[str], None] = _noop
) -> int:
    """Create the slots and options for ``contents`` on ``pack``.

    Returns the number of content items created.
    """
    content_items_created = 0
    for position, entry in enumerate(contents):
        options = slot_options(entry)

        # Skip if content is the pack itself (only for fixed slots)
        if len(options) == 1:
            content_name, _qty_min, _qty_max, _value_cp, _symbol = options[0]
            if content_name.lower() == pack.name.lower():
                continue

        slot = ContainerSlot.objects.create(
            container=pack,
            chance_pct=100,
            unknown=False,
            position=position,
        )
        for content_name, qty_min, qty_max, value_cp, symbol in options:
            content_item, created = _get_or_create_content_item(
                club, content_name, value_cp, symbol, coin_range=None
            )
            if created:
                content_items_created += 1
                log(f"    Created content item: {content_name}")

            gear = GEAR_BY_NAME.get(content_name.lower())
            if gear is not None and gear.unit_name and not content_item.is_stacked:
                # An old club has a plain item here: one whole bundle, not N units.
                qty_min = qty_max = 1
            ContainerSlotOption.objects.create(
                slot=slot,
                item=content_item,
                qty_min=qty_min,
                qty_max=qty_max,
                weight=1,
            )
    return content_items_created


def _process_pack(club: Club, pack_name: str, contents: list, log: Callable[[str], None]) -> str:
    """Process a single pack. Returns a status string."""
    pack = _get_pack_item(club, pack_name)
    if not pack:
        log(f"  {pack_name}: not in catalogue, skipping")
        return "not_in_catalogue"

    # A pack with slots is already configured (by an earlier run or an admin).
    if pack.slots.exists():
        log(f"  {pack_name}: already configured, skipping")
        return "already_configured"

    if not pack.is_container:
        pack.is_container = True
        pack.save(update_fields=["is_container"])
        log(f"  {pack_name}: set is_container=True")

    content_items_created = build_pack_slots(club, pack, contents, log)

    try:
        validate_container_config(pack)
    except Exception as e:
        raise PackSeedingError(f"Validation failed for {pack_name}: {e}") from e

    log(
        f"  {pack_name}: configured ({len(contents)} slots, "
        f"{content_items_created} new content items)"
    )
    return "configured"


def seed_pack_containers(club: Club, log: Callable[[str], None] | None = None) -> PackSeedSummary:
    """Seed all 5e packs as containers with fixed slots for a club.

    Idempotent: existing packs with slots are skipped.
    Only configures packs already in the club's catalogue.

    Args:
        club: The club to seed packs for.
        log: Optional callback that receives one progress line per step.

    Returns:
        PackSeedSummary with counts of configured/skipped packs.

    Raises:
        PackSeedingError: If validation fails for a pack.
    """
    log = log or _noop
    summary = PackSeedSummary()

    with transaction.atomic():
        for pack_name, contents in PACKS.items():
            result = _process_pack(club, pack_name, contents, log)
            if result == "configured":
                summary.configured += 1
            elif result == "not_in_catalogue":
                summary.skipped_not_in_catalogue += 1
            elif result == "already_configured":
                summary.skipped_already_configured += 1

    return summary
