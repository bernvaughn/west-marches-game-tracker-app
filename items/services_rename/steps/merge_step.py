"""Step 2: Merge duplicate items."""

from collections.abc import Callable

from accounts.models import Club
from items.models import Item
from items.seed_names import VARIANT_RENAMES
from items.services_rename.merge_items import _merge_items


def _merge_step(club: Club, log: Callable[[str], None]) -> list[str]:
    """Step 2: Merge duplicate items (old names + new names that map to same target).

    Returns list of merge report lines.
    """
    merges = []

    # Build reverse mapping: target_name -> list of source names
    target_to_sources = {}
    for old_name, new_name in VARIANT_RENAMES.items():
        target_to_sources.setdefault(new_name, set()).add(old_name)
    # Also include the target name itself as a possible source
    for target_name in target_to_sources:
        target_to_sources[target_name].add(target_name)

    for target_name, source_names in target_to_sources.items():
        # Gather all items with names in source_names
        items = list(
            Item.objects.filter(club=club, name__in=source_names, retired=False).order_by("pk")
        )
        if len(items) <= 1:
            continue

        # Keep lowest ID as target
        target = items[0]
        sources = items[1:]

        log(f'  Merging {len(sources)} item(s) into "{target.name}" (pk={target.pk})')
        for source in sources:
            merge_lines = _merge_items(club, source, target, log)
            merges.extend(merge_lines)

        # Ensure target has the correct final name
        if target.name != target_name:
            target.name = target_name
            target.save(update_fields=["name"])
            log(f'  Renamed merged target to "{target_name}"')

    return merges
