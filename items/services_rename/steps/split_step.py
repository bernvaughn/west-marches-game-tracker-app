"""Step 3: Split the map case."""

from collections.abc import Callable

from accounts.models import Club
from items.models import Item
from items.seed_names import MAP_CASE, OLD_MAP_CASE_NAMES, SCROLL_CASE
from items.services_rename.merge_items import _merge_items


def _split_map_case_step(club: Club, log: Callable[[str], None]) -> list[str]:
    """Step 3: Split the map case.

    - "Case, Map or Scroll" and "Map or Scroll Case" -> "Map Case"
    - Create "Scroll Case" if missing (only if there were old case items or Map Case exists)
    Returns list of split report lines.
    """
    splits = []

    # Find all items with old map case names
    old_items = list(
        Item.objects.filter(club=club, name__in=OLD_MAP_CASE_NAMES, retired=False).order_by("pk")
    )

    # Also check if "Map Case" already exists
    map_case_item = Item.objects.filter(club=club, name=MAP_CASE, retired=False).first()
    if map_case_item:
        old_items.insert(0, map_case_item)  # Put existing Map Case first (lowest ID wins)

    # Only proceed if there are old case items or Map Case exists
    if not old_items:
        # No old case items and no Map Case - nothing to do
        return splits

    if len(old_items) > 1:
        # Merge all into the lowest ID
        target = old_items[0]
        sources = old_items[1:]
        log(f'  Merging {len(sources)} map case item(s) into "{MAP_CASE}" (pk={target.pk})')
        for source in sources:
            merge_lines = _merge_items(club, source, target, log)
            splits.extend(merge_lines)

    # Ensure the survivor is named "Map Case"
    survivor = old_items[0]
    if survivor.name != MAP_CASE:
        survivor.name = MAP_CASE
        survivor.save(update_fields=["name"])
        splits.append(f"{survivor.name} -> {MAP_CASE}")
        log(f'  Renamed map case to "{MAP_CASE}"')

    # Create Scroll Case if missing
    scroll_case = Item.objects.filter(club=club, name=SCROLL_CASE, retired=False).first()
    if not scroll_case:
        scroll_case = Item.objects.create(
            club=club,
            name=SCROLL_CASE,
            value_cp=100,
            symbol="\U0001f4dc",
            description="Holds scrolls.",
            retired=False,
        )
        splits.append(f"Created {SCROLL_CASE}")
        log(f'  Created "{SCROLL_CASE}" (pk={scroll_case.pk})')
        # Copy the survivor's tags (the union after the merge) onto the new Scroll Case.
        survivor_tags = list(survivor.tags.filter(club=club))
        if survivor_tags:
            scroll_case.tags.set(survivor_tags)
            log(f'    Copied {len(survivor_tags)} tag(s) from "{survivor.name}" to "{SCROLL_CASE}"')
    else:
        log(f'  "{SCROLL_CASE}" already exists (pk={scroll_case.pk})')

    # Only report split if something actually changed
    if splits:
        splits.append(f"Split: {', '.join(OLD_MAP_CASE_NAMES)} -> {MAP_CASE} + {SCROLL_CASE}")

    return splits
