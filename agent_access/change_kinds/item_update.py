"""The item_update change kind."""

from character_options.srd_edits import note_srd_edit
from items.enchanting import GeneratedItemLocked, ensure_hand_editable
from items.weights import format_weight

from ..field_help import field_label
from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .item import (
    ARMOR_KEYS,
    ITEM_FIELDS,
    active_name_clash,
    armor_text,
    clean_armor,
    clean_proposed_tags,
    comparable_fields,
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
    tags_for_undo,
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
)

EDITABLE_FIELDS = [
    "symbol",
    "description",
    "details",
    "gm_details",
    "rarity",
    "magic_type",
    "value_cp",
    "weight_lb",
    "weight_units",
    "is_container",
    "is_stacked",
    "no_starting_equipment",
    "unit_name",
    "value_units",
    "slots",
    "coins_min_cp",
    "coins_max_cp",
    "coins_round_cp",
    "leaves_behind_item_id",
    "leaves_behind_qty",
    "armor_base_ac",
    "armor_dex",
    "ac_bonus",
    "tags",
]

# Lowercase labels for the Summary column of the Proposed changes list.
SUMMARY_LABELS = {
    "new_name": "name",
    "weight_hundredth_lb": "weight",
    "value_cp": "value",
    "gm_details": "gm details",
    "no_starting_equipment": "not allowed as starting equipment",
    "coins_min_cp": "coins min",
    "coins_max_cp": "coins max",
    "coins_round_cp": "coins round",
    "leaves_behind_item_id": "leaves behind",
    "leaves_behind_qty": "leaves behind qty",
    "armor_base_ac": "base AC",
    "armor_dex": "Dexterity rule",
    "ac_bonus": "AC bonus",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus fields to change.

    - Rejects unknown keys
    - Name required (200 max) and identifies the item (case-insensitive)
    - Accepts new_name to rename (also checked for active clash)
    - Validates each provided field
    - slots present = replace whole table (only if is_container true, effective value)
    - At least one field must be provided
    - Update refuses to flip is_stacked when items.services.can_toggle_stacked is false
    """
    raw = saved_payload_to_raw(raw)
    unknown = set(raw.keys()) - set(ITEM_FIELDS) - {"new_name", "traits"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))

    # Update and retire identify active items only
    from items.models import Item

    item = Item.objects.for_club(club).filter(retired=False, name__iexact=name).first()
    if item is None:
        raise ChangeInvalid(
            f"No active catalogue item with name {name!r} in this club.",
            errors={"name": f"No active catalogue item with name {name!r} in this club."},
        )

    try:
        ensure_hand_editable(item)
    except GeneratedItemLocked as exc:
        raise ChangeInvalid(str(exc)) from exc

    raw = convert_legacy_traits(raw, item)
    provided = [field for field in EDITABLE_FIELDS if field in raw]
    has_new_name = "new_name" in raw
    if not provided and not has_new_name:
        message = "At least one field to change must be provided."
        raise ChangeInvalid(message, errors={"__all__": message})

    cleaned = {"name": name}

    # Validate each provided field
    if "symbol" in raw:
        cleaned["symbol"] = validate_symbol(raw["symbol"])
    if "description" in raw:
        cleaned["description"] = validate_text_field(raw["description"], "description")
    if "details" in raw:
        cleaned["details"] = validate_text_field(raw["details"], "details")
    if "gm_details" in raw:
        cleaned["gm_details"] = validate_text_field(raw["gm_details"], "gm_details")
    if "rarity" in raw:
        cleaned["rarity"] = validate_rarity(raw["rarity"])
    if "magic_type" in raw:
        cleaned["magic_type"] = validate_magic_type(raw["magic_type"])
    if "value_cp" in raw:
        cleaned["value_cp"] = validate_value_cp(raw["value_cp"])
    if "weight_lb" in raw:
        cleaned["weight_hundredth_lb"] = validate_weight_lb(raw["weight_lb"])
    if "is_container" in raw:
        cleaned["is_container"] = bool(raw["is_container"])
    if "is_stacked" in raw:
        cleaned["is_stacked"] = bool(raw["is_stacked"])
    if "no_starting_equipment" in raw:
        cleaned["no_starting_equipment"] = bool(raw["no_starting_equipment"])
    if "unit_name" in raw:
        cleaned["unit_name"] = validate_unit_name(raw["unit_name"])
    if "value_units" in raw:
        cleaned["value_units"] = validate_value_units(raw["value_units"])
    if "weight_units" in raw:
        cleaned["weight_units"] = validate_weight_units(raw["weight_units"])
    if any(key in raw for key in ARMOR_KEYS):
        current = {key: getattr(item, key) for key in ARMOR_KEYS}
        cleaned.update(clean_armor(raw, current=current))
    if "slots" in raw:
        cleaned["slots"] = raw["slots"]
    if "tags" in raw:
        cleaned["tags"] = clean_proposed_tags(club, raw["tags"], item_tag_names(item))
    if has_new_name:
        cleaned["new_name"] = validate_name(raw["new_name"])

    # Leaves-behind fields: validate with effective (current) values when given.
    lb_keys = {"leaves_behind_item_id", "leaves_behind_qty"}
    if lb_keys & set(raw.keys()):
        lb_current = {
            "leaves_behind_item_id": item.leaves_behind_id,
            "leaves_behind_qty": item.leaves_behind_qty,
        }
        cleaned.update(validate_leaves_behind_fields(club, raw, item=item, current=lb_current))

    # Coin fields: validate via validate_coin_fields with effective values.
    # Also validate when is_container changes, so a stored range on a
    # non-container is refused (flip to non-container keeping the range).
    coin_keys = {"coins_min_cp", "coins_max_cp", "coins_round_cp"}
    has_coin_key = bool(coin_keys & set(raw.keys()))
    has_container_key = "is_container" in raw
    if has_coin_key or has_container_key:
        coin_raw = {k: raw[k] for k in coin_keys if k in raw}
        coin_current = {
            "coins_min_cp": item.coins_min_cp,
            "coins_max_cp": item.coins_max_cp,
            "coins_round_cp": item.coins_round_cp,
        }
        eff_is_container = cleaned.get("is_container", item.is_container)
        cleaned.update(validate_coin_fields(coin_raw, eff_is_container, coin_current))

    # Cross-field validation: use effective values (proposed or current)
    eff_is_container = cleaned.get("is_container", item.is_container)
    eff_is_stacked = cleaned.get("is_stacked", item.is_stacked)
    eff_unit_name = cleaned.get("unit_name", item.unit_name)
    eff_value_units = cleaned.get("value_units", item.value_units)
    eff_weight_units = cleaned.get("weight_units", item.weight_units)

    validate_stack_rules(
        eff_is_stacked, eff_unit_name, eff_value_units, eff_weight_units, eff_is_container
    )

    # Refuse to flip is_stacked when can_toggle_stacked is false
    if "is_stacked" in cleaned:
        from items.services import can_toggle_stacked

        if not can_toggle_stacked(item):
            msg = "This item is owned or in use, so stacked cannot be toggled. Convert it instead."
            raise ChangeInvalid(
                msg,
                errors={"is_stacked": msg},
            )

    # If new_name provided, check for active name clash (excluding this item)
    if has_new_name:
        clash = active_name_clash(club, cleaned["new_name"], exclude_pk=item.pk)
        if clash is not None:
            msg = f"An active catalogue item with this name already exists (item_id={clash.pk})"
            raise ChangeInvalid(
                msg,
                errors={"new_name": msg},
            )

    # If becoming container (wasn't before), need slots in payload or existing
    # (unless a coin range is set, then slots may be empty)
    if eff_is_container and not item.is_container:
        has_range = bool(
            cleaned.get("coins_min_cp") is not None
            or cleaned.get("coins_max_cp") is not None
            or cleaned.get("coins_round_cp") is not None
        )
        if "slots" not in cleaned or not cleaned.get("slots"):
            if not has_range:
                raise ChangeInvalid(
                    "A new container needs at least one slot.",
                    errors={"slots": "A new container needs at least one slot."},
                )

    # Validate slots if provided
    if "slots" in cleaned:
        has_range = bool(
            cleaned.get("coins_min_cp") is not None
            or cleaned.get("coins_max_cp") is not None
            or cleaned.get("coins_round_cp") is not None
        )
        cleaned["slots"] = validate_slots(
            club,
            eff_is_container,
            cleaned["slots"],
            container_pk=item.pk,
            allow_empty=has_range,
        )
    elif eff_is_container and cleaned.get("is_container") is True:
        # is_container changed to true but no slots provided
        # require at least one slot for new container
        pass  # Let apply handle this

    return cleaned


def apply_payload_to_item(item, payload):
    """Apply cleaned proposal fields to an Item instance (no save).

    Handles the same field loop and rename as ``apply()``:
    - Sets each field from payload (symbol, description, details,
      gm_details, rarity, magic_type, value_cp, weight_hundredth_lb,
      is_container, is_stacked, unit_name, value_units)
    - is_stacked false resets unit_name and value_units
    - new_name renames the item
    Returns the (mutated, unsaved) item.
    """
    for field, value in payload.items():
        if field in ("name", "slots", "new_name", "tags"):
            continue
        if field == "description":
            item.description = value
        elif field == "details":
            item.details = value
        elif field == "gm_details":
            item.gm_details = value
        elif field == "rarity":
            item.rarity = value
        elif field == "magic_type":
            item.magic_type = value
        elif field == "value_cp":
            item.value_cp = value
        elif field == "weight_hundredth_lb":
            item.weight_hundredth_lb = value
        elif field == "is_container":
            item.is_container = value
        elif field == "is_stacked":
            item.is_stacked = value
            if not value:
                item.unit_name = ""
                item.value_units = 1
        elif field == "no_starting_equipment":
            item.no_starting_equipment = value
        elif field == "unit_name":
            item.unit_name = value
        elif field == "value_units":
            item.value_units = value
        elif field == "weight_units":
            item.weight_units = value
        elif field == "symbol":
            item.symbol = value
        elif field == "coins_min_cp":
            item.coins_min_cp = value
        elif field == "coins_max_cp":
            item.coins_max_cp = value
        elif field == "coins_round_cp":
            item.coins_round_cp = value
        elif field == "leaves_behind_item_id":
            item.leaves_behind_id = value
        elif field == "leaves_behind_qty":
            item.leaves_behind_qty = value or 1
        elif field in ARMOR_KEYS:
            setattr(item, field, value)

    # Handle rename
    if "new_name" in payload:
        item.name = payload["new_name"]

    return item


def snapshot(club, cleaned: dict) -> dict:
    """Current field values of the item plus slots and item id."""
    from items.models import Item

    item = Item.objects.for_club(club).filter(retired=False, name__iexact=cleaned["name"]).first()
    if item is None:
        return {}
    fields = item_fields(item)
    fields["weight_hundredth_lb"] = item.weight_hundredth_lb
    return {
        "fields": fields,
        "slots": item_slots(item),
        "tags": item_tag_names(item),
        "item_id": item.pk,
    }


def apply(change, actor):
    """Update the named fields of the item, replace slots when given, store applied, return it.

    Refuses (ChangeInvalid) if the item's current fields/slots no longer match the
    snapshot taken at proposal time ("changed since proposal").
    """
    from items.containers import validate_container_config
    from items.models import Item

    payload = change.effective_payload or {}
    name = payload.get("name", "")
    # Use item_id from snapshot for exact lookup (handles rename and retired items)
    target_id = change.before.get("item_id")
    if target_id is None:
        # Fallback for old proposals without item_id
        item = Item.objects.for_club(change.club).filter(retired=False, name__iexact=name).first()
    else:
        item = Item.objects.for_club(change.club).filter(pk=target_id).first()
    if item is None:
        raise ChangeInvalid(f"No active catalogue item with name {name!r} in this club.")

    try:
        ensure_hand_editable(item)
    except GeneratedItemLocked as exc:
        raise ChangeInvalid(str(exc)) from exc

    payload = convert_legacy_traits(payload, item)

    # Stale check: current fields and slots must match the snapshot taken at proposal.

    # Stale check: compare only the fields that are in ITEM_FIELDS
    before_fields, before_tags = normalize_legacy_snapshot(
        change.before.get("fields", {}), change.before.get("tags"), item
    )
    current_fields = comparable_fields(before_fields, item_fields(item))
    for field in ITEM_FIELDS:
        if field in ("slots", "tags"):
            continue
        if before_fields.get(field) != current_fields.get(field):
            raise ChangeInvalid(
                "This item changed since it was proposed. Open it again and re-propose.",
            )
    if item_slots(item) != change.before.get("slots", []):
        raise ChangeInvalid(
            "This item's slots changed since it was proposed. Open it again and re-propose.",
        )

    if before_tags is not None and not same_tag_names(item_tag_names(item), before_tags):
        raise ChangeInvalid(
            "This item's tags changed since it was proposed. Open it again and re-propose.",
        )
    current_tags = item_tag_names(item)
    tags = tags_for_apply(change.club, payload["tags"], current_tags) if "tags" in payload else None

    # Apply field changes (shared with preview)
    apply_payload_to_item(item, payload)

    # If becoming non-container, slots become inert (leave them, don't delete)
    # If becoming container, need slots
    # Check original is_container value from snapshot
    was_container = change.before.get("fields", {}).get("is_container", False)
    if payload.get("is_container") is True and not was_container:
        # Was not a container, now is - need slots
        # (unless a coin range is set, then slots may be empty)
        has_range = bool(
            payload.get("coins_min_cp") is not None
            or payload.get("coins_max_cp") is not None
            or payload.get("coins_round_cp") is not None
        )
        if not payload.get("slots") and not has_range:
            raise ChangeInvalid(
                "A new container needs at least one slot.",
                errors={"slots": "A new container needs at least one slot."},
            )

    # Replace slots if provided
    if "slots" in payload:
        replace_slots(item, payload["slots"])
        validate_container_config(item)
    elif not item.is_container:
        # If no longer a container, slots are left as-is (inert)
        pass

    note_srd_edit(item)
    item.save()
    if tags is not None:
        item.tags.set(tags)

    change.applied = {
        "fields": item_fields(item),
        "slots": item_slots(item),
        "tags": item_tag_names(item),
        "item_id": item.pk,
    }
    change.target = item
    return item


def undo(change, actor) -> None:
    """Restore the snapshot when the item still equals applied; refuses if an item
    in the old table is gone."""
    from items.models import Item

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    # Use change.target or applied item_id to find the exact item (handles rename)
    target_id = change.target_id or change.applied.get("item_id")
    if target_id is None:
        raise ChangeNotUndoable("The item no longer exists")
    item = Item.objects.for_club(change.club).filter(pk=target_id).first()
    if item is None:
        raise ChangeNotUndoable("The item no longer exists")

    # Old snapshots (before no_starting_equipment) lack that key, so an undo must
    # not refuse on a field the snapshot never recorded. Compare the applied
    # state to the item now, only for fields present in the before snapshot.
    before_fields, before_tags = normalize_legacy_snapshot(
        change.before.get("fields", {}), change.before.get("tags"), item
    )
    applied_fields, applied_tags = normalize_legacy_snapshot(
        change.applied.get("fields", {}), change.applied.get("tags"), item
    )
    legacy_traits = "traits" in change.before.get("fields", {})
    current_fields = comparable_fields(before_fields, item_fields(item))
    for key, applied_value in applied_fields.items():
        if key == "slots":
            continue
        if key not in before_fields:
            continue
        if key not in current_fields:
            continue
        if applied_value != current_fields[key]:
            raise ChangeNotUndoable("The item was edited after it was updated")
    if item_slots(item) != change.applied.get("slots", []):
        raise ChangeNotUndoable("The item's slots were edited after it was updated")
    current_tags = item_tag_names(item)
    if applied_tags is not None and not same_tag_names(current_tags, applied_tags):
        raise ChangeNotUndoable("The item's tags were edited after it was updated")
    old_tag_names = before_tags
    if old_tag_names is None and legacy_traits:
        # Legacy proposal without a tag snapshot: take back only the tags the trait text added.
        old_tag_names = _legacy_undo_tags(change, item, current_tags)
    old_tags = tags_for_undo(change.club, old_tag_names) if old_tag_names is not None else None

    # Check if any option item in the old slots table is gone
    old_slots = change.before.get("slots", [])
    for slot in old_slots:
        for opt in slot.get("options", []):
            if not Item.objects.for_club(change.club).filter(pk=opt["item_id"]).exists():
                raise ChangeNotUndoable(
                    f"An item in the old loot table (id={opt['item_id']}) no longer exists."
                )

    # Restore fields
    item.name = before_fields.get("name", item.name)
    item.symbol = before_fields.get("symbol", "")
    item.description = before_fields.get("description", "")
    item.details = before_fields.get("details", "")
    item.gm_details = before_fields.get("gm_details", "")
    item.rarity = before_fields.get("rarity", "")
    item.magic_type = before_fields.get("magic_type", "")
    item.value_cp = before_fields.get("value_cp", 0)
    # Convert weight_lb string back to hundredths
    weight_lb_str = before_fields.get("weight_lb")
    if weight_lb_str is not None:
        item.weight_hundredth_lb = validate_weight_lb(weight_lb_str)
    else:
        item.weight_hundredth_lb = None
    # Restore weight_units only if the snapshot recorded it
    if "weight_units" in before_fields:
        item.weight_units = before_fields["weight_units"]
    item.is_container = before_fields.get("is_container", False)
    item.is_stacked = before_fields.get("is_stacked", False)
    # Restore no_starting_equipment only if it was in the snapshot
    if "no_starting_equipment" in before_fields:
        item.no_starting_equipment = before_fields.get("no_starting_equipment", False)
    item.unit_name = before_fields.get("unit_name", "")
    item.value_units = before_fields.get("value_units", 1)
    item.coins_min_cp = before_fields.get("coins_min_cp")
    item.coins_max_cp = before_fields.get("coins_max_cp")
    item.coins_round_cp = before_fields.get("coins_round_cp")
    for key in ARMOR_KEYS:
        if key in before_fields:
            setattr(item, key, before_fields[key])
    # Restore leaves-behind only if the snapshot recorded it
    if "leaves_behind_item_id" in before_fields:
        item.leaves_behind_id = before_fields["leaves_behind_item_id"]
    if "leaves_behind_qty" in before_fields:
        item.leaves_behind_qty = before_fields["leaves_behind_qty"]

    # Restore slots
    replace_slots(item, change.before.get("slots", []))

    item.save()
    if old_tags is not None:
        item.tags.set(old_tags)


def _legacy_undo_tags(change, item, current_tags):
    """Tag names to restore for a legacy update that recorded no tag snapshot."""
    from items.models import normalize_tag_name
    from items.trait_conversion import split_traits

    before_traits = change.before["fields"].get("traits", "")
    applied_traits = change.applied.get("fields", {}).get("traits", "")
    before_names = {normalize_tag_name(n) for n in split_traits(before_traits)[0]}
    applied_names = {normalize_tag_name(n) for n in split_traits(applied_traits)[0]}
    drop = applied_names - before_names
    keep = [name for name in current_tags if normalize_tag_name(name) not in drop]
    known = {normalize_tag_name(name) for name in keep}
    return keep + [n for n in split_traits(before_traits)[0] if normalize_tag_name(n) not in known]


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field: before = snapshot, after = payload."""
    from ledger.coins import format_coins

    before = change.before or {}
    before_fields, before_tags = normalize_legacy_snapshot(
        before.get("fields", {}), before.get("tags"), None
    )
    payload = convert_legacy_traits(
        change.effective_payload or {},
        tags=before_tags or [],
        description=before_fields.get("description", ""),
    )
    rows = []

    for field in ITEM_FIELDS:
        if field in ("slots", "tags") or field in ARMOR_KEYS:
            continue
        before_val = before_fields.get(field)
        after_val = payload.get(field, before_val)
        if field == "value_cp":
            if before_val is not None:
                before_str = f"{format_coins(before_val)} ({before_val} cp)"
            else:
                before_str = "—"
            if after_val is not None:
                after_str = f"{format_coins(after_val)} ({after_val} cp)"
            else:
                after_str = "—"
        elif field == "weight_lb":
            before_hundredths = before_fields.get("weight_hundredth_lb")
            after_hundredths = payload.get("weight_hundredth_lb", before_hundredths)
            if before_hundredths is not None:
                before_str = format_weight(before_hundredths, precision=2)
            else:
                before_str = "not listed"
            if after_hundredths is not None:
                after_str = format_weight(after_hundredths, precision=2)
            else:
                after_str = "not listed"
        elif field in ("is_container", "is_stacked", "no_starting_equipment"):
            before_str = "Yes" if before_val else "No"
            after_str = "Yes" if after_val else "No"
        elif field in ("coins_min_cp", "coins_max_cp", "coins_round_cp"):
            if before_val not in (None, ""):
                before_str = f"{format_coins(before_val)} ({before_val} cp)"
            else:
                before_str = "—"
            if after_val not in (None, ""):
                after_str = f"{format_coins(after_val)} ({after_val} cp)"
            else:
                after_str = "—"
        elif field == "leaves_behind_item_id":
            names = item_names(change.club, [v for v in (before_val, after_val) if v])
            before_str = (
                names.get(before_val, f"item:{before_val}") if before_val not in (None, "") else "—"
            )
            after_str = (
                names.get(after_val, f"item:{after_val}") if after_val not in (None, "") else "—"
            )
        else:
            before_str = fmt_value(before_val)
            after_str = fmt_value(after_val)
        rows.append(DiffRow(label=field_label(field), before=before_str, after=after_str))

    before_armor = {k: before_fields.get(k) for k in ARMOR_KEYS if k in before_fields}
    after_armor = {**before_armor, **{k: payload[k] for k in ARMOR_KEYS if k in payload}}
    rows.append(
        DiffRow(
            label=field_label("armor"),
            before=armor_text(before_armor),
            after=armor_text(after_armor),
        )
    )

    # new_name row if present
    if "new_name" in payload:
        rows.append(
            DiffRow(
                label=field_label("new_name"),
                before="—",
                after=payload["new_name"],
            )
        )

    after_tags = payload.get("tags", before_tags)
    new = new_tag_names(change.club, after_tags) if after_tags else ()
    rows.append(
        DiffRow(
            label="Tags",
            before=format_tag_names(before_tags),
            after=format_tag_names(after_tags, new),
        )
    )

    # Slots
    before_slots = before.get("slots", [])
    after_slots = payload.get("slots", before_slots)
    rows.append(
        DiffRow(
            label=field_label("slots"),
            before=format_slots_text(before_slots),
            after=format_slots_text(after_slots),
        )
    )

    return rows


item_update = ChangeKind(
    key="item_update",
    label="Update item",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(item_update)
