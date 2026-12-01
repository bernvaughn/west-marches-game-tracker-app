"""Step 1: Rename items in place."""

from collections.abc import Callable

from accounts.models import Club
from items.models import Item
from items.seed_names import VARIANT_RENAMES
from items.services_rename.helpers import _get_non_retired_items
from items.services_rename.seed_profile import _item_matches_seed


def _rename_step(club: Club, log: Callable[[str], None]) -> tuple[list[str], list[str]]:
    """Step 1: Rename items in place where name matches old seed name and item was never edited.

    Only renames if there's exactly one source item for a target and no target exists.
    If multiple items map to the same target, all are deferred to merge step.

    Returns (renames, left_alone).
    """
    renames = []
    left_alone = []

    # Build a set of all target names that already exist (non-retired)
    existing_targets = set(
        Item.objects.filter(
            club=club, name__in=VARIANT_RENAMES.values(), retired=False
        ).values_list("name", flat=True)
    )

    # Group source items by target name
    target_to_sources = {}
    for old_name, new_name in VARIANT_RENAMES.items():
        items = _get_non_retired_items(club, old_name)
        if not items:
            continue
        target_to_sources.setdefault(new_name, []).extend(items)

    # Process each target
    for new_name, source_items in target_to_sources.items():
        # If target already exists in DB, defer all to merge
        if new_name in existing_targets:
            for item in source_items:
                log(f'  "{item.name}": target "{new_name}" exists, deferring to merge')
            continue

        # If multiple source items for this target, defer all to merge
        if len(source_items) > 1:
            for item in source_items:
                log(f'  "{item.name}": multiple sources for "{new_name}", deferring to merge')
            continue

        # Exactly one source item, no target exists - check if it matches seed
        item = source_items[0]
        matches, reasons = _item_matches_seed(item, new_name)
        if matches:
            item.name = new_name
            item.save(update_fields=["name"])
            renames.append(f"{item.name} -> {new_name}")
            log(f'  Renamed "{item.name}" -> "{new_name}" (pk={item.pk})')
            existing_targets.add(new_name)
        else:
            reason = "; ".join(reasons)
            left_alone.append(f"{item.name}: edited ({reason})")
            log(f'  Left alone "{item.name}" (pk={item.pk}): {reason}')

    return renames, left_alone
