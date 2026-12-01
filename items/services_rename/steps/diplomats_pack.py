"""Step 4: Update Diplomat's Pack slots."""

from collections.abc import Callable

from accounts.models import Club
from items.models import ContainerSlot, ContainerSlotOption, Item
from items.seed_names import MAP_CASE, SCROLL_CASE


def _update_diplomats_pack_slots(club: Club, log: Callable[[str], None]) -> list[str]:
    """Step 4: Update Diplomat's Pack slots to new choice format.

    Only updates if pack still has the old seeded shape (fixed slot with 2x Map/Scroll Case).
    Returns list of report lines.
    """
    report = []

    pack = Item.objects.filter(club=club, name="Diplomat's Pack", retired=False).first()
    if not pack:
        log("  Diplomat's Pack not found, skipping")
        return report

    # Check if pack already has slots
    if not pack.slots.exists():
        log("  Diplomat's Pack has no slots, skipping")
        return report

    # Check for old shape: fixed slot at position 1 or 2 with "Map or Scroll Case" qty 2
    # or "Map Case" qty 2 (already partially converted)
    old_shape = False
    case_slots_to_remove = []
    for slot in pack.slots.all().order_by("position"):
        opts = list(slot.options.all())
        if len(opts) == 1:
            opt = opts[0]
            if (
                opt.item.name in ("Map or Scroll Case", "Case, Map or Scroll", "Map Case")
                and opt.qty_min == 2
            ):
                old_shape = True
                case_slots_to_remove.append(slot)

    if not old_shape:
        log("  Diplomat's Pack does not have old seeded shape, leaving alone")
        report.append("Diplomat's Pack: left alone (not old seeded shape)")
        return report

    # Check if already converted to new choice slots (positions 1 and 2 with Map/Scroll options)
    choice_slots = 0
    for slot in pack.slots.all().order_by("position"):
        opts = list(slot.options.all())
        if len(opts) == 2:
            names = {o.item.name for o in opts}
            if names == {MAP_CASE, SCROLL_CASE}:
                choice_slots += 1

    if choice_slots >= 2:
        log("  Diplomat's Pack already has choice slots, leaving alone")
        report.append("Diplomat's Pack: left alone (already converted)")
        return report

    # Remove old case slots
    for slot in case_slots_to_remove:
        log(f"  Removing old case slot at position {slot.position}")
        slot.delete()

    # Find next available positions for new slots
    used_positions = set(pack.slots.values_list("position", flat=True))
    pos1 = 1
    while pos1 in used_positions:
        pos1 += 1
    used_positions.add(pos1)
    pos2 = pos1 + 1
    while pos2 in used_positions:
        pos2 += 1

    # Create new choice slots
    map_case = Item.objects.get(club=club, name=MAP_CASE)
    scroll_case = Item.objects.get(club=club, name=SCROLL_CASE)

    for pos in (pos1, pos2):
        slot = ContainerSlot.objects.create(
            container=pack,
            chance_pct=100,
            unknown=False,
            position=pos,
        )
        ContainerSlotOption.objects.create(slot=slot, item=map_case, qty_min=1, qty_max=1, weight=1)
        ContainerSlotOption.objects.create(
            slot=slot, item=scroll_case, qty_min=1, qty_max=1, weight=1
        )
        log(f"  Created choice slot at position {pos} with Map Case / Scroll Case")

    # Validate
    from items.containers import validate_container_config

    validate_container_config(pack)

    report.append("Diplomat's Pack: updated to two choice slots (Map Case / Scroll Case)")
    return report
