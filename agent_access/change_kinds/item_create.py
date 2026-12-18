"""The item_create change kind."""

from items.weights import format_weight

from ..field_help import field_label
from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .item import (
    ARMOR_KEYS,
    ITEM_FIELDS,
    active_name_clash,
    armor_text,
    clean_armor,
    clean_proposed_tags,
    convert_legacy_traits,
    format_slots_text,
    format_tag_names,
    item_fields,
    item_names,
    item_slots,
    item_tag_names,
    new_tag_names,
    normalize_legacy_snapshot,
    replace_slots,
    same_tag_names,
    saved_payload_to_raw,
    tags_for_apply,
    validate_coin_fields,
    validate_leaves_behind_fields,
    validate_magic_type,
    validate_name,
    validate_rarity,
    validate_slots,
    validate_stack_rules,
    validate_symbol,
    validate_text_field,
    validate_unit_name,
    validate_value_cp,
    validate_value_units,
    validate_weight_lb,
    validate_weight_units,
    with_armor_defaults,
)


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of all item fields plus slots.

    - Rejects unknown keys
    - Name required (200 max), unique among active items
    - Text fields 5000 max, symbol 8 max, unit_name 40 max
    - rarity and magic_type must be stored key or blank
    - value_cp whole number 0..MAX_INT; bool refused
    - weight_lb: 0 or more, at most 2 decimals, at most MAX_INT
      hundredths. Omitted/null stays null.
    - Stacked needs unit name. value_units >= 1. Non-stacked with
      unit_name or value_units != 1 refused.
    - Stacked and container together refused.
    - slots only when is_container true. New container needs at least
      one slot (unless a coin range is set, then slots may be empty).
    - Each slot: chance_pct 1-100, unknown default false. 1 to
      MAX_SLOT_OPTIONS options.
    - Each option: item_id (non-retired, same club, not container
      itself), qty_min>=1, qty_max>=qty_min, weight>=1.
    - Depth (max 3) and cycles checked.
    - Coin range: coins_min_cp, coins_max_cp, coins_round_cp in copper.
      Only on a container. Errors name the field.
    """
    raw = convert_legacy_traits(saved_payload_to_raw(raw))
    unknown = set(raw.keys()) - set(ITEM_FIELDS)
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))
    symbol = validate_symbol(raw.get("symbol"))
    description = validate_text_field(raw.get("description"), "description")
    details = validate_text_field(raw.get("details"), "details")
    gm_details = validate_text_field(raw.get("gm_details"), "gm_details")
    rarity = validate_rarity(raw.get("rarity"))
    magic_type = validate_magic_type(raw.get("magic_type"))
    value_cp = validate_value_cp(raw.get("value_cp", 0))
    weight_hundredth_lb = validate_weight_lb(raw.get("weight_lb"))
    is_container = bool(raw.get("is_container", False))
    is_stacked = bool(raw.get("is_stacked", False))
    no_starting_equipment = bool(raw.get("no_starting_equipment", False))
    unit_name = validate_unit_name(raw.get("unit_name"))
    value_units = validate_value_units(raw.get("value_units", 1))
    weight_units = validate_weight_units(raw.get("weight_units", 1))
    slots = raw.get("slots")

    validate_stack_rules(is_stacked, unit_name, value_units, weight_units, is_container)

    clash = active_name_clash(club, name)
    if clash is not None:
        msg = f"An active catalogue item with this name already exists (item_id={clash.pk})"
        raise ChangeInvalid(
            msg,
            errors={"name": msg},
        )

    # Leaves-behind fields: same club, not itself, not retired, no loops.
    leaves_behind_fields = validate_leaves_behind_fields(club, raw)

    # Validate coin fields first, then compute has_range from cleaned values
    coin_fields = validate_coin_fields(raw, is_container)
    has_range = (
        coin_fields["coins_min_cp"] is not None
        or coin_fields["coins_max_cp"] is not None
        or coin_fields["coins_round_cp"] is not None
    )
    cleaned_slots = validate_slots(club, is_container, slots, allow_empty=has_range)

    cleaned = {
        "name": name,
        "symbol": symbol,
        "description": description,
        "details": details,
        "gm_details": gm_details,
        "rarity": rarity,
        "magic_type": magic_type,
        "value_cp": value_cp,
        "weight_hundredth_lb": weight_hundredth_lb,
        "weight_units": weight_units,
        "is_container": is_container,
        "is_stacked": is_stacked,
        "no_starting_equipment": no_starting_equipment,
        "unit_name": unit_name,
        "value_units": value_units,
        "slots": cleaned_slots,
        "coins_min_cp": coin_fields["coins_min_cp"],
        "coins_max_cp": coin_fields["coins_max_cp"],
        "coins_round_cp": coin_fields["coins_round_cp"],
        "leaves_behind_item_id": leaves_behind_fields["leaves_behind_item_id"],
        "leaves_behind_qty": leaves_behind_fields["leaves_behind_qty"],
    }
    cleaned.update(clean_armor(raw))
    if "tags" in raw:
        cleaned["tags"] = clean_proposed_tags(club, raw["tags"])
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new item."""
    return {}


def apply(change, actor):
    """Create the Item in the change's club, create slots, run
    validate_container_config, store applied."""
    from items.models import Item

    # Use effective_payload (edited_payload if set, else payload)
    payload = convert_legacy_traits(change.effective_payload or {})

    # Re-check active name clash (case-insensitive)
    clash = active_name_clash(change.club, payload["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An active catalogue item with this name already exists (item_id={clash.pk})"
        )

    tags = tags_for_apply(change.club, payload["tags"]) if "tags" in payload else None

    create_payload = {k: v for k, v in payload.items() if k not in ("slots", "tags")}
    # The MCP-facing name is leaves_behind_item_id; the model column is leaves_behind_id.
    if "leaves_behind_item_id" in create_payload:
        create_payload["leaves_behind_id"] = create_payload.pop("leaves_behind_item_id")
    item = Item.objects.create(club=change.club, **create_payload)
    if tags is not None:
        item.tags.set(tags)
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
    if tags is not None:
        change.applied["tags"] = item_tag_names(item)
    change.target = item
    return item


def undo(change, actor) -> None:
    """Delete the item if it is approved, exists, fields/slots still equal applied,
    and nothing references the item (own slots excluded from reference check)."""
    from items.models import Item

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    item = (
        Item.objects.for_club(change.club).select_for_update().filter(pk=change.target_id).first()
    )
    if item is None:
        raise ChangeNotUndoable("The item no longer exists")

    # Check fields and slots still match applied
    applied = change.applied or {}
    # Old applied snapshots (before weight_units) lack that key. Default it to 1
    # so the comparison does not refuse on a field the snapshot never recorded.
    applied_fields = dict(applied.get("fields", {}))
    applied_fields.setdefault("weight_units", 1)
    applied_fields = with_armor_defaults(applied_fields)
    applied_fields, applied_tags = normalize_legacy_snapshot(
        applied_fields, applied.get("tags"), item
    )
    if item_fields(item) != applied_fields:
        raise ChangeNotUndoable("The item was edited after it was created")
    if item_slots(item) != applied.get("slots"):
        raise ChangeNotUndoable("The item's slots were edited after it was created")
    if applied_tags is not None and not same_tag_names(item_tag_names(item), applied_tags):
        raise ChangeNotUndoable("The item's tags were edited after it was created")

    # Check references - skip own slots
    for rel in item._meta.related_objects:
        if rel.related_model.__name__ == "ContainerSlot":
            continue
        if rel.related_model._default_manager.filter(**{rel.field.name: item}).exists():
            raise ChangeNotUndoable("The item is referenced and cannot be deleted")

    item.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field. Weight shows via format_weight with 2 decimals;
    value via format_coins. Slots show as before/after text lines."""
    from ledger.coins import format_coins

    payload = convert_legacy_traits(change.effective_payload or {})
    rows = []
    for field in ITEM_FIELDS:
        if field in ("slots", "tags") or field in ARMOR_KEYS:
            continue
        value = payload.get(field)
        if field == "value_cp":
            if value is not None:
                after = f"{format_coins(value)} ({value} cp)"
            else:
                after = "—"
        elif field == "weight_lb":
            hundredths = payload.get("weight_hundredth_lb")
            if hundredths is not None:
                after = format_weight(hundredths, precision=2)
            else:
                after = "not listed"
        elif field in ("is_container", "is_stacked", "no_starting_equipment"):
            after = "Yes" if value else "No"
        elif field in ("coins_min_cp", "coins_max_cp", "coins_round_cp"):
            if value not in (None, ""):
                after = f"{format_coins(value)} ({value} cp)"
            else:
                after = "—"
        elif field == "leaves_behind_item_id":
            if value not in (None, ""):
                after = item_names(change.club, [value]).get(int(value), f"item:{value}")
            else:
                after = "—"
        else:
            after = str(value) if value not in (None, "") else "—"
        rows.append(DiffRow(label=field_label(field), before="—", after=after))

    rows.append(DiffRow(label=field_label("armor"), before="—", after=armor_text(payload)))

    tags = payload.get("tags")
    new = new_tag_names(change.club, tags) if tags else ()
    rows.append(DiffRow(label="Tags", before="—", after=format_tag_names(tags, new)))

    # Slots
    slots_after = payload.get("slots", [])
    rows.append(
        DiffRow(label=field_label("slots"), before="—", after=format_slots_text(slots_after))
    )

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
