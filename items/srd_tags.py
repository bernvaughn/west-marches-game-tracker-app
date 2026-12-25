"""SRD item to tag map and seeding logic (U206).

This module defines which seeded SRD items receive which tags, and the function
to apply those tags to a club's items.
"""

from dataclasses import dataclass

from django.db import transaction

from items.models import Item, ItemTag
from items.tags import seed_club_tags

# Exact seeded item name -> tuple of tag names (all tags are in SRD_TAG_NAMES)
SRD_ITEM_TAGS: dict[str, tuple[str, ...]] = {
    # SRD weapons no starting kit holds
    "Greatclub": ("weapon",),
    "Light Hammer": ("weapon", "light", "metal"),
    "Sling": ("weapon",),
    "Glaive": ("weapon", "martial", "metal"),
    "Halberd": ("weapon", "martial", "metal"),
    "Lance": ("weapon", "martial"),
    "Maul": ("weapon", "martial", "metal"),
    "Morningstar": ("weapon", "martial", "metal"),
    "Pike": ("weapon", "martial"),
    "Trident": ("weapon", "martial", "metal"),
    "War Pick": ("weapon", "martial", "metal"),
    "Whip": ("weapon", "martial"),
    "Blowgun": ("weapon", "martial"),
    "Hand Crossbow": ("weapon", "martial", "light"),
    "Heavy Crossbow": ("weapon", "martial"),
    "Musket": ("weapon", "martial", "metal"),
    "Pistol": ("weapon", "martial", "metal"),
    # Martial swords: weapon, martial, sword, metal
    "Longsword": ("weapon", "martial", "sword", "metal"),
    "Greatsword": ("weapon", "martial", "sword", "metal"),
    "Shortsword": ("weapon", "martial", "sword", "metal", "light"),
    "Scimitar": ("weapon", "martial", "sword", "metal", "light"),
    "Rapier": ("weapon", "martial", "sword", "metal"),
    # Martial axes/hammer: weapon, martial, metal
    "Battleaxe": ("weapon", "martial", "metal"),
    "Greataxe": ("weapon", "martial", "metal"),
    "Warhammer": ("weapon", "martial", "metal"),
    # Martial bow: weapon, martial
    "Longbow": ("weapon", "martial"),
    # Simple weapons: weapon, light, metal (no martial)
    "Dagger": ("weapon", "light", "metal"),
    "Handaxe": ("weapon", "light", "metal"),
    "Sickle": ("weapon", "light", "metal"),
    # Simple weapon, metal only
    "Mace": ("weapon", "metal"),
    # Simple weapons: weapon only (Club also light)
    "Club": ("weapon", "light"),
    "Dart": ("weapon",),
    "Javelin": ("weapon",),
    "Quarterstaff": ("weapon",),
    "Spear": ("weapon",),
    "Shortbow": ("weapon",),
    "Light Crossbow": ("weapon",),
    # Armor
    "Leather Armor": ("armor", "light"),
    "Scale Mail": ("armor", "medium", "metal"),
    "Chain Mail": ("armor", "heavy", "metal"),
    # Shields
    "Shield": ("shield", "armor", "metal"),
    "Wooden Shield": ("shield", "armor"),
    # Ammunition
    "Arrows": ("ammunition",),
    "Crossbow Bolts": ("ammunition",),
    "Sling Bullets": ("ammunition",),
    "Firearm Bullets": ("ammunition",),
    "Needles": ("ammunition",),
}


@dataclass(frozen=True)
class SrdTagResult:
    """Result of tagging SRD items for a club."""

    tagged: int
    """Number of items that received new tags."""

    already_tagged: int
    """Number of items skipped because they already had tags."""

    missing: list[str]
    """Names that had no matching item in the club."""

    retired: list[str]
    """Names where all matching items were retired."""

    ambiguous: list[str]
    """Names with more than one active item in the club."""

    tags_created: list[str]
    """Tag names created by seed_club_tags (non-SRD tags are never created)."""

    changes: list[tuple[str, list[str]]]
    """List of (item name, tag names added) for items that were tagged."""


def tag_srd_items(club, only_untagged: bool = True) -> SrdTagResult:
    """Tag seeded SRD items in ``club`` according to ``SRD_ITEM_TAGS``.

    Args:
        club: The club whose items to tag.
        only_untagged: If True (default), skip items that already have any tags
            (including retired tags). If False, add tags to already-tagged items
            without removing their existing tags.

    Returns:
        SrdTagResult with counts, skipped name lists, and changes.

    Behavior:
    1. Runs ``seed_club_tags(club)`` to ensure all SRD tags exist.
    2. Loads the club's active (non-retired) tags, keyed by lower-case name.
    3. Loads all club items whose name is in ``SRD_ITEM_TAGS`` in one query,
       grouping by exact name and prefetching their tags.
    4. For each name in ``SRD_ITEM_TAGS``:
       - No rows: add to ``missing``.
       - All rows retired: add to ``retired``.
       - More than one active row: add to ``ambiguous``.
       - One active row: if ``only_untagged`` and item has tags, add to
         ``already_tagged``; else add the tags and record in ``changes``.
    5. Returns the result. This function writes; the caller wraps in a
       rolled-back transaction for dry runs.
    """
    # 1. Ensure all SRD tags exist for this club
    tags_created = seed_club_tags(club)

    # 2. Load club's active tags, keyed by lower-case name
    tag_qs = ItemTag.objects.filter(club=club, retired=False)
    tag_by_lower = {tag.name.lower(): tag for tag in tag_qs}

    # 3. Load club items for all mapped names, prefetch tags
    names = list(SRD_ITEM_TAGS.keys())
    items = list(Item.objects.filter(club=club, name__in=names).prefetch_related("tags"))

    # Group by exact name (case-sensitive)
    items_by_name: dict[str, list[Item]] = {}
    for item in items:
        items_by_name.setdefault(item.name, []).append(item)

    missing: list[str] = []
    retired: list[str] = []
    ambiguous: list[str] = []
    already_tagged = 0
    tagged = 0
    changes: list[tuple[str, list[str]]] = []

    for name, tag_names in SRD_ITEM_TAGS.items():
        name_items = items_by_name.get(name, [])

        if not name_items:
            missing.append(name)
            continue

        # Separate active and retired
        active_items = [it for it in name_items if not it.retired]
        _ = [it for it in name_items if it.retired]

        if not active_items:
            retired.append(name)
            continue

        if len(active_items) > 1:
            ambiguous.append(name)
            continue

        # Exactly one active item
        item = active_items[0]

        # Check if item already has tags (including retired tags on the item)
        existing_tag_names = set(item.tags.values_list("name", flat=True))
        if only_untagged and existing_tag_names:
            already_tagged += 1
            continue

        # Get or create the tag objects for this club
        tags_to_add = []
        for tag_name in tag_names:
            tag_lower = tag_name.lower()
            tag = tag_by_lower.get(tag_lower)
            if tag is None:
                # Tag was retired or doesn't exist (shouldn't happen after seed_club_tags,
                # but an admin could have retired it after seeding). Skip this tag.
                continue
            tags_to_add.append(tag)

        if tags_to_add:
            with transaction.atomic():
                item.tags.add(*tags_to_add)
            added_names = [t.name for t in tags_to_add]
            changes.append((name, added_names))
            tagged += 1

    return SrdTagResult(
        tagged=tagged,
        already_tagged=already_tagged,
        missing=missing,
        retired=retired,
        ambiguous=ambiguous,
        tags_created=tags_created,
        changes=changes,
    )


def tag_named_items(club, names) -> int:
    """Tag the club's active, untagged items of these SRD names. Return how many were tagged."""
    seed_club_tags(club)
    tag_by_lower = {t.name.lower(): t for t in ItemTag.objects.filter(club=club, retired=False)}
    tagged = 0
    items = Item.objects.filter(club=club, name__in=list(names), retired=False)
    for item in items.prefetch_related("tags"):
        if item.name not in SRD_ITEM_TAGS or item.tags.exists():
            continue
        tags = [
            tag_by_lower[n.lower()] for n in SRD_ITEM_TAGS[item.name] if n.lower() in tag_by_lower
        ]
        if tags:
            item.tags.add(*tags)
            tagged += 1
    return tagged
