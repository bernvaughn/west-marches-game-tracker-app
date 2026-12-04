"""The item_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .item import (
    ITEM_FIELDS,
    apply_fields,
    active_name_clash,
    find_item,
    format_slots_text,
    format_weight,
    item_fields,
    item_slots,
    replace_slots,
    validate_magic_type,
    validate_name,
    validate_rarity,
    validate_slots,
    validate_stack_rules,
    validate_symbol,
    validate_unit_name,
    validate_value_cp,
    validate_value_units,
    validate_weight_lb,
    validate_text_field,
    validate_unit_name,
    validate_value_cp,
    validate_value_units,
    validate_weight_lb,
)


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of all item fields plus slots.

    - Rejects unknown keys
    - Name required (200 max), unique among active items
    - Text fields 5000 max, symbol 8 max, unit_name 40 max
    - rarity and magic_type must be stored key or blank
    - value_cp whole number 0..MAX_INT; bool refused
    - weight_lb: 0 or more, at most 2 decimals, at most MAX_INT hundredths. Omitted/null stays null.
    - Stacked needs unit name. value_units >= 1. Non-stacked with unit_name or value_units != 1 refused.
    - Stacked and container together refused.
    - slots only when is_container true. New container needs at least one slot.
    - Each slot: chance_pct 1-100, unknown default false. 1 to MAX_SLOT_OPTIONS options.
    - Each option: item_id (non-retired, same club, not container itself), qty_min>=1, qty_max>=qty_min, weight>=1.
    - Depth (max 3) and cycles checked.
    """
    unknown = set(raw.keys()) - set(ITEM_FIELDS)
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))
    symbol = validate_symbol(raw.get("symbol"))
    description = validate_text_field(raw.get("description"), "description")
    traits = validate_text_field(raw.get("traits"), "traits")
    details = validate_text_field(raw.get("details"), "details")
    gm_details = validate_text_field(raw.get("gm_details"), "gm_details")
    rarity = validate_rarity(raw.get("rarity"))
    magic_type = validate_magic_type(raw.get("magic_type"))
    value_cp = validate_value_cp(raw.get("value_cp", 0))
    weight_hundredth_lb = validate_weight_lb(raw.get("weight_lb"))
    is_container = bool(raw.get("is_container", False))
    is_stacked = bool(raw.get("is_stacked", False))
    unit_name = validate_unit_name(raw.get("unit_name"))
    value_units = validate_value_units(raw.get("value_units", 1))
    slots = raw.get("slots")

    validate_stack_rules(is_stacked, unit_name, value_units, is_container)

    clash = active_name_clash(club, name)
    if clash is not None:
        raise ChangeInvalid(
            f"An active catalogue item with this name already exists (item_id={clash.pk})",
            errors={
                "name": f"An active catalogue item with this name already exists (item_id={clash.pk})"
            },
        )

    cleaned_slots = validate_slots(club, is_container, slots)

    return {
        "name": name,
        "symbol": symbol,
        "description": description,
        "traits": traits,
        "details": details,
        "gm_details": gm_details,
        "rarity": rarity,
        "magic_type": magic_type,
        "value_cp": value_cp,
        "weight_hundredth_lb": weight_hundredth_lb,
        "is_container": is_container,
        "is_stacked": is_stacked,
        "unit_name": unit_name,
        "value_units": value_units,
        "slots": cleaned_slots,
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new item."""
    return {}


def apply(change, actor):
    """Create the Item in the change's club, create slots, run validate_container_config, store applied."""
    from items.models import Item

    # Use effective_payload (edited_payload if set, else payload)
    payload = change.effective_payload if hasattr(change, "effective_payload") else (
        change.edited_payload if change.edited_payload is not None else change.payload
    )

    # Re-check active name clash (case-insensitive)
    clash = active_name_clash(change.club, payload["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An active catalogue item with this name already exists (item_id={clash.pk})"
        )

    item = Item.objects.create(club=change.club, **{k: payload[k] for k in payload if k != "slots"})
    if payload.get("slots"):
        replace_slots(item, payload["slots"])
        # Run full container config validation (depth, cycles)
        from items.containers import validate_container_config
        validate_container_config(item)

    change.applied = {
        "fields": item_fields(item),
        "slots": item_slots(item),
        "item_id": item.pk,
    }
    change.target = item
    return item


def undo(change, actor) -> None:
    """Delete the item if it is approved, exists, fields/slots still equal applied,
    and nothing references the item (own slots excluded from reference check)."""
    from items.models import Item
    from items.services import item_is_referenced
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    item = (
        Item.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=change.target_id)
        .first()
    )
    if item is None:
        raise ChangeNotUndoable("The item no longer exists")

    # Check fields and slots still match applied
    applied = change.applied or {}
    if item_fields(item) != applied.get("fields"):
        raise ChangeNotUndoable("The item was edited after it was created")
    if item_slots(item) != applied.get("slots"):
        raise ChangeNotUndoable("The item's slots were edited after it was created")

    # Check references - skip own slots
    for rel in item._meta.related_objects:
        if rel.related_model.__name__ == "ContainerSlot":
            continue
        if rel.related_model._default_manager.filter(**{rel.field.name: item}).exists():
            raise ChangeNotUndoable("The item is referenced and cannot be deleted")

    item.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field. Weight shows via format_weight; value via format_coins.
    Slots show as before/after text lines."""
    from ledger.coins import format_coins

    payload = change.effective_payload if hasattr(change, "effective_payload") else (
        change.edited_payload if change.edited_payload is not None else change.payload
    )
    rows = []
    labels = {
        "name": "Name",
        "symbol": "Symbol",
        "description": "Description",
        "traits": "Traits",
        "details": "Details",
        "gm_details": "GM-only details",
        "rarity": "Rarity",
        "magic_type": "Magic type",
        "value_cp": "Value",
        "weight_lb": "Weight",
        "is_container": "Is container",
        "is_stacked": "Is stacked",
        "unit_name": "Unit name",
        "value_units": "Value units",
    }
    for field in ITEM_FIELDS:
        if field == "slots":
            continue
        value = payload.get(field)
        if field == "value_cp":
            after = format_coins(value) if value else "—"
        elif field == "weight_lb":
            after = format_weight(payload.get("weight_hundredth_lb")) if payload.get("weight_hundredth_lb") is not None else "not listed"
        elif field in ("is_container", "is_stacked"):
            after = "Yes" if value else "No"
        else:
            after = str(value) if value not in (None, "") else "—"
        rows.append(DiffRow(label=labels[field], before="—", after=after))

    # Slots
    slots_after = payload.get("slots", [])
    rows.append(DiffRow(label="Loot table", before="—", after=format_slots_text(slots_after)))

    return rows


item_create = ChangeKind(
    key="item_create",
    label="Create item",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(item_create)