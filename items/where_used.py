"""Service to find all references to an item across the club.

Returns a structured report with lists (capped at 25 rows each) and totals,
plus aggregate counts. GM-only data (unknown container slots) is filtered by
the can_see_gm flag.
"""

from typing import Any

from accounts.scoping import club_queryset
from downtime.models import AdventureChoice, DowntimeEntryItem
from items.models import ContainerSlotOption, Item, ItemTag
from player_characters.models import JunkMark
from quests.models import QuestRequirement, QuestReward
from shops.models import ShopStock
from starting_equipment.models import (
    MagicItemStartingOption,
    MagicStartingSlot,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassLine,
    StartingEquipmentRequest,
)

MAX_ROWS = 25


def _club_qs(model, club):
    """Return a queryset for the model scoped to the club."""
    return club_queryset(model.objects, club)


def item_usage(club, item: Item, *, can_see_gm: bool) -> dict[str, Any]:
    """Find all references to an item within the club.

    Args:
        club: The club to search in.
        item: The item to find references for.
        can_see_gm: Whether the caller can see GM-only details (unknown slots).

    Returns:
        A dict with keys:
        - container_slots: list of {container_id, container_name,
          slot_position, chance_pct, unknown, options: [{item_id,
          item_name, qty_min, qty_max, weight}]} (capped)
        - container_slots_total: total count
        - shop_stock: list of {shop_id, shop_name, quantity,
          bundle_units} (capped)
        - shop_stock_total: total count
        - quest_requirements: list of {quest_id, quest_name,
          quantity} (capped)
        - quest_requirements_total: total count
        - quest_rewards: list of {quest_id, quest_name, quantity,
          coins} (capped)
        - quest_rewards_total: total count
        - downtime_rewards: list of {action_id, action_name,
          entry_id, entry_label, quantity} (capped)
        - downtime_rewards_total: total count
        - starting_equipment: list of {template_id, template_name,
          type, class_or_background_name, quantity, is_choice,
          choice_group} (capped)
        - starting_equipment_total: total count
        - leaves_behind_from: list of {item_id, item_name, qty} (capped)
        - leaves_behind_from_total: total count
        - counts: {
            characters_holding: int,
            units_held: int,
            stalls: int,
            starting_requests: int,
            magic_slots: int,
            pending_batch_lines: int,
        }
        - total_references: int (sum of all list totals + counts)
    """
    if item.club_id != club.pk:
        return _empty_report()

    # 1. Container slots (ContainerSlotOption.item)
    container_slots_data = _get_container_slots(club, item, can_see_gm)

    # 2. Shop stock (ShopStock.item)
    shop_stock_data = _get_shop_stock(club, item)

    # 3. Quest requirements (QuestRequirement.item)
    quest_req_data = _get_quest_requirements(club, item)

    # 4. Quest rewards (QuestReward.item)
    quest_reward_data = _get_quest_rewards(club, item)

    # 5. Downtime rewards (DowntimeEntryItem.item)
    downtime_data = _get_downtime_rewards(club, item, can_see_gm=can_see_gm)

    # 6. Starting equipment (class lines, background lines, magic options)
    starting_eq_data = _get_starting_equipment(club, item)

    # 6b. Items that leave this one behind when consumed
    leaves_behind_data = _get_leaves_behind_from(club, item)

    # 7. Adventure gates (AdventureChoice.gate_item)
    adventure_gates_data = _get_adventure_gates(club, item)

    # 8. Counts only
    counts_data = _get_counts(club, item)

    # Calculate totals
    list_totals = (
        container_slots_data["total"]
        + shop_stock_data["total"]
        + quest_req_data["total"]
        + quest_reward_data["total"]
        + downtime_data["total"]
        + starting_eq_data["total"]
        + leaves_behind_data["total"]
        + adventure_gates_data["total"]
    )
    total_references = list_totals

    return {
        "container_slots": container_slots_data["rows"],
        "container_slots_total": container_slots_data["total"],
        "shop_stock": shop_stock_data["rows"],
        "shop_stock_total": shop_stock_data["total"],
        "quest_requirements": quest_req_data["rows"],
        "quest_requirements_total": quest_req_data["total"],
        "quest_rewards": quest_reward_data["rows"],
        "quest_rewards_total": quest_reward_data["total"],
        "downtime_rewards": downtime_data["rows"],
        "downtime_rewards_total": downtime_data["total"],
        "starting_equipment": starting_eq_data["rows"],
        "starting_equipment_total": starting_eq_data["total"],
        "leaves_behind_from": leaves_behind_data["rows"],
        "leaves_behind_from_total": leaves_behind_data["total"],
        "adventure_gates": adventure_gates_data["rows"],
        "adventure_gates_total": adventure_gates_data["total"],
        "counts": counts_data,
        "total_references": total_references,
    }


def usage_warnings(club, kind_key: str, payload: dict, *, can_see_gm: bool) -> list[str]:
    """Generate warning messages for item_retire or item_update (rename) proposals.

    Args:
        club: The club.
        kind_key: "item_retire" or "item_update".
        payload: The proposal payload (must contain "name", and for item_update
            may contain "new_name").
        can_see_gm: Whether the caller can see GM-only details.

    Returns:
        List of plain warning sentences. Empty if no references or not a
        retire/rename.
    """
    if kind_key not in ("item_retire", "item_update"):
        return []

    name = payload.get("name", "").strip()
    if not name:
        return []

    # For item_update, only warn if new_name differs (case-insensitive)
    if kind_key == "item_update":
        new_name = payload.get("new_name", "").strip()
        if not new_name or new_name.casefold() == name.casefold():
            return []

    # Find the active item by name (case-insensitive)
    item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
    if not item:
        return []

    usage = item_usage(club, item, can_see_gm=can_see_gm)

    if usage["total_references"] == 0:
        return []

    # Build warning sentences
    warnings = []
    sections = []

    if usage["container_slots_total"]:
        container_names = _format_names(usage["container_slots"], "container_name")
        sections.append(
            f"{usage['container_slots_total']} container loot slot"
            f"{'s' if usage['container_slots_total'] != 1 else ''} "
            f"({container_names})"
        )

    if usage["shop_stock_total"]:
        shop_names = _format_names(usage["shop_stock"], "shop_name")
        sections.append(
            f"{usage['shop_stock_total']} shop stock line"
            f"{'s' if usage['shop_stock_total'] != 1 else ''} "
            f"({shop_names})"
        )

    if usage["quest_requirements_total"]:
        quest_names = _format_names(usage["quest_requirements"], "quest_name")
        sections.append(
            f"{usage['quest_requirements_total']} quest requirement"
            f"{'s' if usage['quest_requirements_total'] != 1 else ''} "
            f"({quest_names})"
        )

    if usage["quest_rewards_total"]:
        quest_names = _format_names(usage["quest_rewards"], "quest_name")
        sections.append(
            f"{usage['quest_rewards_total']} quest reward"
            f"{'s' if usage['quest_rewards_total'] != 1 else ''} "
            f"({quest_names})"
        )

    if usage["downtime_rewards_total"]:
        action_names = _format_names(usage["downtime_rewards"], "action_name")
        sections.append(
            f"{usage['downtime_rewards_total']} downtime reward entr"
            f"{'ies' if usage['downtime_rewards_total'] != 1 else 'y'} "
            f"({action_names})"
        )

    if usage["starting_equipment_total"]:
        template_names = _format_names(usage["starting_equipment"], "template_name")
        sections.append(
            f"{usage['starting_equipment_total']} starting equipment line"
            f"{'s' if usage['starting_equipment_total'] != 1 else ''} "
            f"({template_names})"
        )

    if usage["leaves_behind_from_total"]:
        leaver_names = _format_names(usage["leaves_behind_from"], "item_name")
        sections.append(
            f"{usage['leaves_behind_from_total']} item"
            f"{'s' if usage['leaves_behind_from_total'] != 1 else ''} "
            f"leaving it behind ({leaver_names})"
        )

    if usage["adventure_gates_total"]:
        gate_names = _format_names(usage["adventure_gates"], "choice_label")
        sections.append(
            f"{usage['adventure_gates_total']} adventure gate"
            f"{'s' if usage['adventure_gates_total'] != 1 else ''} "
            f"({gate_names})"
        )

    counts = usage["counts"]
    if counts["characters_holding"]:
        sections.append(
            f"{counts['characters_holding']} character"
            f"{'s' if counts['characters_holding'] != 1 else ''} holding it"
        )

    if counts["stalls"]:
        sections.append(
            f"{counts['stalls']} player stall{'s' if counts['stalls'] != 1 else ''} offering it"
        )

    if counts["starting_requests"]:
        sections.append(
            f"{counts['starting_requests']} pending starting equipment request"
            f"{'s' if counts['starting_requests'] != 1 else ''}"
        )

    if counts["magic_slots"]:
        sections.append(
            f"{counts['magic_slots']} magic starting slot"
            f"{'s' if counts['magic_slots'] != 1 else ''} referencing it"
        )

    if counts["pending_batch_lines"]:
        sections.append(
            f"{counts['pending_batch_lines']} pending batch line"
            f"{'s' if counts['pending_batch_lines'] != 1 else ''}"
        )

    action = (
        "Retiring" if kind_key == "item_retire" else f'Renaming to "{payload.get("new_name", "")}"'
    )
    if sections:
        warnings.append(f'{action} "{name}" leaves it still used by {", ".join(sections)}.')
    else:
        # Fallback (shouldn't happen since total_references > 0)
        warnings.append(f'{action} "{name}" leaves it still referenced.')

    return warnings


def _empty_report() -> dict[str, Any]:
    return {
        "container_slots": [],
        "container_slots_total": 0,
        "shop_stock": [],
        "shop_stock_total": 0,
        "quest_requirements": [],
        "quest_requirements_total": 0,
        "quest_rewards": [],
        "quest_rewards_total": 0,
        "downtime_rewards": [],
        "downtime_rewards_total": 0,
        "starting_equipment": [],
        "starting_equipment_total": 0,
        "leaves_behind_from": [],
        "leaves_behind_from_total": 0,
        "adventure_gates": [],
        "adventure_gates_total": 0,
        "counts": {
            "characters_holding": 0,
            "units_held": 0,
            "stalls": 0,
            "starting_requests": 0,
            "magic_slots": 0,
            "pending_batch_lines": 0,
        },
        "total_references": 0,
    }


def _get_container_slots(club, item: Item, can_see_gm: bool) -> dict[str, Any]:
    """Find ContainerSlotOption rows referencing the item."""
    qs = (
        ContainerSlotOption.objects.for_club(club)
        .filter(item=item)
        .select_related("slot__container")
        .order_by("slot__container__name", "slot__position", "id")
    )

    # Filter unknown slots for non-GM before counting to avoid leaking info
    if not can_see_gm:
        qs = qs.filter(slot__unknown=False)

    rows = []
    total = 0
    for opt in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        slot = opt.slot
        container = slot.container
        rows.append(
            {
                "container_id": container.pk,
                "container_name": container.name,
                "slot_position": slot.position,
                "chance_pct": slot.chance_pct,
                "unknown": slot.unknown,
                "options": [
                    {
                        "item_id": opt.item_id,
                        "item_name": opt.item.name,
                        "qty_min": opt.qty_min,
                        "qty_max": opt.qty_max,
                        "weight": opt.weight,
                    }
                ],
            }
        )

    return {"rows": rows, "total": total}


def _get_shop_stock(club, item: Item) -> dict[str, Any]:
    """Find ShopStock rows referencing the item."""
    qs = (
        ShopStock.objects.for_club(club)
        .filter(item=item)
        .select_related("shop")
        .order_by("shop__name", "bundle_units", "id")
    )

    rows = []
    total = 0
    for stock in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "shop_id": stock.shop_id,
                "shop_name": stock.shop.name,
                "quantity": stock.quantity,
                "bundle_units": stock.bundle_units,
            }
        )

    return {"rows": rows, "total": total}


def _get_quest_requirements(club, item: Item) -> dict[str, Any]:
    """Find QuestRequirement rows referencing the item."""
    qs = (
        QuestRequirement.objects.for_club(club)
        .filter(item=item)
        .select_related("quest")
        .order_by("quest__name", "id")
    )

    rows = []
    total = 0
    for req in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "quest_id": req.quest_id,
                "quest_name": req.quest.name,
                "quantity": req.quantity,
            }
        )

    return {"rows": rows, "total": total}


def _get_quest_rewards(club, item: Item) -> dict[str, Any]:
    """Find QuestReward rows referencing the item."""
    qs = (
        QuestReward.objects.for_club(club)
        .filter(item=item)
        .select_related("quest")
        .order_by("quest__name", "id")
    )

    rows = []
    total = 0
    for reward in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "quest_id": reward.quest_id,
                "quest_name": reward.quest.name,
                "quantity": reward.quantity,
                "coins": reward.coins,
            }
        )

    return {"rows": rows, "total": total}


def _get_downtime_rewards(club, item: Item, *, can_see_gm: bool) -> dict[str, Any]:
    """Find DowntimeEntryItem rows referencing the item.

    Secret outcome entries (``shown=False``) are hidden from non-GM callers.
    """
    qs = (
        DowntimeEntryItem.objects.for_club(club)
        .filter(item=item)
        .select_related("entry__action")
        .order_by("entry__action__name", "entry__order", "id")
    )

    # Filter secret adventure outcome rewards from non-GM callers.
    if not can_see_gm:
        qs = qs.filter(entry__shown=True)

    rows = []
    total = 0
    for entry_item in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        entry = entry_item.entry
        action = entry.action
        rows.append(
            {
                "action_id": action.pk,
                "action_name": action.name,
                "entry_id": entry.pk,
                "entry_label": entry.label,
                "quantity": entry_item.quantity,
            }
        )

    return {"rows": rows, "total": total}


def _get_adventure_gates(club, item: Item) -> dict[str, Any]:
    """Find AdventureChoice rows that gate on this item (gate_kind='item')."""
    qs = (
        AdventureChoice.objects.filter(
            prompt__action__club=club,
            gate_kind=AdventureChoice.GateKind.ITEM,
            gate_item=item,
        )
        .select_related("prompt", "prompt__action", "gate_item")
        .order_by("prompt__action__name", "prompt__order", "order", "id")
    )

    rows = []
    total = 0
    for choice in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        prompt = choice.prompt
        action = prompt.action
        rows.append(
            {
                "action_id": action.pk,
                "action_name": action.name,
                "choice_id": choice.pk,
                "choice_label": choice.label,
                "prompt_text": prompt.text,
                "prompt_order": prompt.order,
                "gate_kind": choice.gate_kind,
                "gate_item_id": item.pk,
                "gate_item_name": item.name,
            }
        )

    return {"rows": rows, "total": total}


def _get_starting_equipment(club, item: Item) -> dict[str, Any]:
    """Find StartingEquipmentClassLine, StartingEquipmentBackgroundLine,
    MagicItemStartingOption referencing the item."""
    rows = []
    total = 0

    # Class lines
    class_qs = (
        StartingEquipmentClassLine.objects.for_club(club)
        .filter(item=item)
        .select_related("class_entry__class_option", "class_entry__template")
        .order_by("class_entry__template__name", "class_entry__class_option__name", "id")
    )
    for line in class_qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "template_id": line.class_entry.template_id,
                "template_name": line.class_entry.template.name,
                "type": "class",
                "class_or_background_name": line.class_entry.class_option.name,
                "quantity": line.quantity,
                "is_choice": line.is_choice,
                "choice_group": line.choice_group or None,
            }
        )

    # Background lines
    bg_qs = (
        StartingEquipmentBackgroundLine.objects.for_club(club)
        .filter(item=item)
        .select_related("background_entry__background_option", "background_entry__template")
        .order_by(
            "background_entry__template__name", "background_entry__background_option__name", "id"
        )
    )
    for line in bg_qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "template_id": line.background_entry.template_id,
                "template_name": line.background_entry.template.name,
                "type": "background",
                "class_or_background_name": line.background_entry.background_option.name,
                "quantity": line.quantity,
                "is_choice": line.is_choice,
                "choice_group": line.choice_group or None,
            }
        )

    # Magic options
    magic_qs = (
        MagicItemStartingOption.objects.for_club(club)
        .filter(item=item)
        .select_related("template")
        .order_by("template__name", "id")
    )
    for opt in magic_qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "template_id": opt.template_id,
                "template_name": opt.template.name,
                "type": "magic_option",
                "class_or_background_name": None,
                "quantity": opt.max_per_character,
                "is_choice": False,
                "choice_group": None,
            }
        )

    return {"rows": rows, "total": total}


def _get_leaves_behind_from(club, item: Item) -> dict[str, Any]:
    """Find items that leave ``item`` behind when consumed."""
    qs = Item.objects.for_club(club).filter(leaves_behind=item).order_by("name", "id")

    rows = []
    total = 0
    for leaver in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        rows.append(
            {
                "item_id": leaver.pk,
                "item_name": leaver.name,
                "qty": leaver.leaves_behind_qty,
            }
        )

    return {"rows": rows, "total": total}


def _get_counts(club, item: Item) -> dict[str, int]:
    """Get aggregate counts for the item."""
    # Characters holding the item (from LedgerLine via ownership_counts)
    from items.usage import ownership_counts

    ownership = ownership_counts(club).get(item.pk)
    characters_holding = ownership.characters if ownership else 0
    units_held = ownership.held if ownership else 0

    # Stalls (JunkMark)
    stalls = JunkMark.objects.for_club(club).filter(item=item).count()

    # Pending starting equipment requests
    starting_requests = (
        StartingEquipmentRequest.objects.for_club(club)
        .filter(item=item, status=StartingEquipmentRequest.Status.PENDING)
        .count()
    )

    # Magic starting slots (picked or requested)
    magic_slots = MagicStartingSlot.objects.for_club(club).filter(item=item).count()

    # Pending batch lines (ProposedLine)
    from agent_access.models import ProposedBatch, ProposedLine

    pending_batch_lines = (
        ProposedLine.objects.for_club(club)
        .filter(item=item, batch__status=ProposedBatch.Status.PENDING)
        .count()
    )

    return {
        "characters_holding": characters_holding,
        "units_held": units_held,
        "stalls": stalls,
        "starting_requests": starting_requests,
        "magic_slots": magic_slots,
        "pending_batch_lines": pending_batch_lines,
    }


def _format_names(rows: list[dict], name_key: str) -> str:
    """Format a list of names from rows, joining with ', '."""
    names = []
    for row in rows:
        val = row.get(name_key)
        if val and val not in names:
            names.append(val)
    return ", ".join(names) if names else "—"


def tag_usage(club, tag: ItemTag, *, can_see_gm: bool) -> dict[str, Any]:
    """Find all adventure gate references to a tag within the club.

    Returns:
        A dict with keys:
        - rows: list of {action_id, action_name, choice_id, choice_label,
          prompt_text, prompt_order, gate_tag_id, gate_tag_name} (capped)
        - total: total count of gate references
    """
    if tag.club_id != club.pk:
        return _empty_tag_report()

    qs = (
        AdventureChoice.objects.filter(
            prompt__action__club=club,
            gate_kind=AdventureChoice.GateKind.TAG,
            gate_tag=tag,
        )
        .select_related("prompt", "prompt__action")
        .order_by("prompt__action__name", "prompt__order", "order", "id")
    )

    rows = []
    total = 0
    for choice in qs:
        total += 1
        if len(rows) >= MAX_ROWS:
            continue
        prompt = choice.prompt
        action = prompt.action
        rows.append(
            {
                "action_id": action.pk,
                "action_name": action.name,
                "choice_id": choice.pk,
                "choice_label": choice.label,
                "prompt_text": prompt.text,
                "prompt_order": prompt.order,
                "gate_tag_id": tag.pk,
                "gate_tag_name": tag.name,
            }
        )

    return {"rows": rows, "total": total}


def _empty_tag_report() -> dict[str, Any]:
    return {"rows": [], "total": 0}
