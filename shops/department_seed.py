"""Seed departments for the default General Store (U363).

A department is a club item tag listed on a shop (U259). This module adds the
ten default departments to the General Store and tags its seeded items into
them. It writes; callers roll back for a dry run.

It never moves an item that already has a department tag, never renames,
removes or reorders a department, and never un-retires a tag. A second run
changes nothing.
"""

from dataclasses import dataclass, field

from django.db.models import Max

from items.models import Item, ItemTag
from items.seed_names import MAP_CASE, SCROLL_CASE
from shops import seeding
from shops.models import MAX_DEPARTMENTS, Shop, ShopDepartment, ShopStock

# (department tag name, seeded item names) in priority order.
DEFAULT_DEPARTMENTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "ammunition",
        ("Arrows", "Crossbow Bolts", "Firearm Bullets", "Sling Bullets", "Needles"),
    ),
    (
        "packs and kits",
        (
            "Burglar's Pack",
            "Diplomat's Pack",
            "Dungeoneer's Pack",
            "Entertainer's Pack",
            "Explorer's Pack",
            "Priest's Pack",
            "Scholar's Pack",
            "Climber's Kit",
            "Healer's Kit",
        ),
    ),
    (
        "spellcasting focus",
        (
            "Crystal (Arcane Focus)",
            "Orb (Arcane Focus)",
            "Rod (Arcane Focus)",
            "Staff (Arcane Focus)",
            "Wand (Arcane Focus)",
            "Sprig of Mistletoe (Druidic Focus)",
            "Staff (Druidic Focus)",
            "Yew Wand (Druidic Focus)",
            "Amulet (Holy Symbol)",
            "Emblem (Holy Symbol)",
            "Reliquary (Holy Symbol)",
            "Component Pouch",
        ),
    ),
    (
        "alchemy",
        (
            "Acid",
            "Alchemist's Fire",
            "Antitoxin",
            "Holy Water",
            "Poison, Basic",
            "Perfume (vial)",
        ),
    ),
    (
        "lighting",
        (
            "Candle",
            "Lamp",
            "Lantern, Bullseye",
            "Lantern, Hooded",
            "Torch",
            "Oil (flask)",
            "Tinderbox",
        ),
    ),
    (
        "tools",
        (
            "Ball Bearings",
            "Bell",
            "Block and Tackle",
            "Caltrops",
            "Chain",
            "Crowbar",
            "Grappling Hook",
            "Hunting Trap",
            "Ladder",
            "Lock",
            "Magnifying Glass",
            "Manacles",
            "Mirror",
            "Net",
            "Pole",
            "Ram, Portable",
            "Rope",
            "Shovel",
            "Signal Whistle",
            "Spikes, Iron",
            "Spyglass",
            "String",
        ),
    ),
    (
        "containers",
        (
            "Backpack",
            "Barrel",
            "Basket",
            "Bottle, Glass",
            "Bucket",
            "Case, Crossbow Bolt",
            MAP_CASE,
            SCROLL_CASE,
            "Chest",
            "Flask",
            "Jug",
            "Pouch",
            "Quiver",
            "Sack",
            "Vial",
            "Waterskin",
        ),
    ),
    ("clothing", ("Fine Clothes", "Traveler's Clothes", "Costume", "Robe")),
    ("camp and food", ("Bedroll", "Blanket", "Tent", "Ration", "Pot, Iron")),
    (
        "writing",
        (
            "Book",
            "Ink (1 oz)",
            "Ink Pen",
            "Map",
            "Paper (one sheet)",
            "Parchment (one sheet)",
        ),
    ),
)


@dataclass(frozen=True)
class DepartmentSeedResult:
    """What ``seed_general_store_departments`` did."""

    no_shop: bool = False
    tags_created: list[str] = field(default_factory=list)
    departments_added: list[str] = field(default_factory=list)
    items_tagged: list[tuple[str, str]] = field(default_factory=list)
    already_in_department: list[str] = field(default_factory=list)
    retired_tags: list[str] = field(default_factory=list)
    no_room: list[str] = field(default_factory=list)


def seed_general_store_departments(club) -> DepartmentSeedResult:
    """Add the default departments to the club's General Store and tag its items."""
    shop = Shop.objects.filter(club=club, name__iexact=seeding.SHOP_NAME).order_by("pk").first()
    if shop is None:
        return DepartmentSeedResult(no_shop=True)

    tags = {tag.name.lower(): tag for tag in ItemTag.objects.filter(club=club)}
    # Tags that already act as a department anywhere in the club.
    department_tag_ids = set(
        ShopDepartment.objects.filter(shop__club=club, tag__retired=False).values_list(
            "tag_id", flat=True
        )
    )
    shop_tag_ids = set(shop.departments.values_list("tag_id", flat=True))
    positions = shop.departments.aggregate(top=Max("position"))["top"] or 0
    count = len(shop_tag_ids)

    tags_created: list[str] = []
    added: list[str] = []
    retired: list[str] = []
    no_room: list[str] = []
    active: list[tuple[ItemTag, tuple[str, ...]]] = []
    for name, item_names in DEFAULT_DEPARTMENTS:
        tag = tags.get(name)
        if tag is None:
            tag = ItemTag.objects.create(club=club, name=name)
            tags[name] = tag
            tags_created.append(name)
        elif tag.retired:
            retired.append(name)
            continue
        if tag.pk not in shop_tag_ids:
            if count >= MAX_DEPARTMENTS:
                no_room.append(name)
                continue
            positions += 1
            count += 1
            ShopDepartment.objects.create(shop=shop, tag=tag, position=positions)
            shop_tag_ids.add(tag.pk)
            added.append(name)
        active.append((tag, item_names))

    wanted = {item_name.lower(): tag for tag, names in active for item_name in names}
    stock_item_ids = ShopStock.objects.filter(shop=shop).values_list("item_id", flat=True)
    items = (
        Item.objects.filter(club=club, pk__in=stock_item_ids, retired=False)
        .prefetch_related("tags")
        .order_by("pk")
    )
    tagged: list[tuple[str, str]] = []
    already: list[str] = []
    for item in items:
        tag = wanted.get(item.name.lower())
        if tag is None:
            continue
        have = {t.pk for t in item.tags.all()}
        if tag.pk in have:
            continue
        # Items that sat in a department before this run are never moved.
        if have & department_tag_ids:
            already.append(item.name)
            continue
        item.tags.add(tag)
        tagged.append((item.name, tag.name))
    return DepartmentSeedResult(
        tags_created=tags_created,
        departments_added=added,
        items_tagged=tagged,
        already_in_department=already,
        retired_tags=retired,
        no_room=no_room,
    )
