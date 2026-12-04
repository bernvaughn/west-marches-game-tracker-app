"""The shop_stock_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow

MAX_LINES = 50
VALID_ACTIONS = {"add", "change", "remove"}


def _validate_line(line: dict, idx: int) -> None:
    """Validate a single line change dict."""
    action = line.get("action")
    if action not in VALID_ACTIONS:
        msg = f"Line {idx}: invalid action '{action}'. Must be one of: add, change, remove"
        raise ChangeInvalid(msg)

    if action == "add":
        if "item_id" not in line:
            raise ChangeInvalid(f"Line {idx}: 'add' requires item_id")
        # Optional fields for add
        for field in ("bundle_units", "quantity", "sell_percent", "buy_percent"):
            if field in line and line[field] is not None:
                if not isinstance(line[field], int):
                    raise ChangeInvalid(f"Line {idx}: {field} must be an integer")
                if field == "bundle_units" and line[field] < 1:
                    raise ChangeInvalid(f"Line {idx}: bundle_units must be at least 1")
                if field == "quantity" and line[field] < 0:
                    raise ChangeInvalid(f"Line {idx}: quantity must be 0 or more")
                if field in ("sell_percent", "buy_percent") and not (0 <= line[field] <= 1000):
                    raise ChangeInvalid(f"Line {idx}: {field} must be between 0 and 1000")

    elif action == "change":
        if "stock_id" not in line:
            raise ChangeInvalid(f"Line {idx}: 'change' requires stock_id")
        # At least one field to change
        change_fields = {
            "quantity",
            "bundle_units",
            "sell_percent",
            "buy_percent",
        } & set(line.keys())
        if not change_fields:
            raise ChangeInvalid(f"Line {idx}: 'change' requires at least one field to change")
        for field in change_fields:
            if line[field] is not None:
                if not isinstance(line[field], int):
                    raise ChangeInvalid(f"Line {idx}: {field} must be an integer")
                if field == "bundle_units" and line[field] < 1:
                    raise ChangeInvalid(f"Line {idx}: bundle_units must be at least 1")
                if field == "quantity" and line[field] < 0:
                    raise ChangeInvalid(f"Line {idx}: quantity must be 0 or more")
                if field in ("sell_percent", "buy_percent") and not (0 <= line[field] <= 1000):
                    raise ChangeInvalid(f"Line {idx}: {field} must be between 0 and 1000")

    elif action == "remove":
        if "stock_id" not in line:
            raise ChangeInvalid(f"Line {idx}: 'remove' requires stock_id")


def _snapshot_stock_line(stock_line) -> dict:
    """Return a snapshot of the editable fields of a ShopStock line."""
    return {
        "quantity": stock_line.quantity,
        "bundle_units": stock_line.bundle_units,
        "sell_percent": stock_line.sell_percent,
        "buy_percent": stock_line.buy_percent,
    }


def _normalize_value(value, field_name: str):
    """Normalize a value for storage: 0 -> None for quantity, sell_percent, buy_percent."""
    if value == 0 and field_name in ("quantity", "sell_percent", "buy_percent"):
        return None
    return value


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict.

    Input:
    - shop_id: int (required)
    - lines: list of line changes (required, max 50)
    - note: str (optional, max 2000)

    Each line is one of:
    - add: {action: "add", item_id: int,
      bundle_units?: int, quantity?: int|null,
      sell_percent?: int, buy_percent?: int}
    - change: {action: "change", stock_id: int,
      bundle_units?: int, quantity?: int|null,
      sell_percent?: int, buy_percent?: int}
    - remove: {action: "remove", stock_id: int}

    Validation:
    - Unknown items -> refuse
    - Retired items -> refuse
    - Duplicate item+bundle_units in shop on "add" -> refuse
    - Stock line doesn't exist on "change"/"remove" -> refuse
    - Limit 50 lines per proposal
    - Reuse ShopStock form validation (percents 0-1000,
      bundle_units >= 1, non-stacked items require bundle_units=1)
    """
    from items.models import Item
    from shops.models import Shop, ShopStock

    # Validate top-level fields
    if "shop_id" not in raw:
        raise ChangeInvalid("shop_id is required")
    shop_id = raw["shop_id"]
    if not isinstance(shop_id, int):
        raise ChangeInvalid("shop_id must be an integer")

    lines = raw.get("lines")
    if not lines or not isinstance(lines, list):
        raise ChangeInvalid("lines is required and must be a non-empty list")
    if len(lines) > MAX_LINES:
        raise ChangeInvalid(f"At most {MAX_LINES} lines allowed per proposal")

    # Validate each line structure
    for idx, line in enumerate(lines):
        _validate_line(line, idx)

    # Verify shop exists and belongs to club
    shop = Shop.objects.for_club(club).filter(pk=shop_id).first()
    if not shop:
        raise ChangeInvalid(f"No shop with id {shop_id} in this club")

    # Collect item_ids for "add" actions
    add_item_ids = [line["item_id"] for line in lines if line["action"] == "add"]
    if add_item_ids:
        items = Item.objects.for_club(club).filter(pk__in=add_item_ids)
        item_map = {item.pk: item for item in items}
        # Check unknown items
        for item_id in add_item_ids:
            if item_id not in item_map:
                raise ChangeInvalid(f"Unknown item id {item_id}")
        # Check retired items
        for item_id in add_item_ids:
            if item_map[item_id].retired:
                raise ChangeInvalid(f"Item {item_map[item_id].name} (id={item_id}) is retired")

    # Collect stock_ids for "change" and "remove" actions
    change_stock_ids = [line["stock_id"] for line in lines if line["action"] == "change"]
    remove_stock_ids = [line["stock_id"] for line in lines if line["action"] == "remove"]
    all_existing_stock_ids = change_stock_ids + remove_stock_ids
    if all_existing_stock_ids:
        existing = ShopStock.objects.filter(
            shop=shop, pk__in=all_existing_stock_ids
        ).select_related("item")
        existing_map = {s.pk: s for s in existing}
        # Check missing stock lines
        for stock_id in all_existing_stock_ids:
            if stock_id not in existing_map:
                raise ChangeInvalid(f"Stock line {stock_id} does not exist in this shop")

    # Check duplicates on "add" - same item + bundle_units in this shop
    for line in lines:
        if line["action"] == "add":
            item_id = line["item_id"]
            bundle_units = line.get("bundle_units", 1)
            if ShopStock.objects.filter(
                shop=shop, item_id=item_id, bundle_units=bundle_units
            ).exists():
                item = item_map[item_id]
                raise ChangeInvalid(
                    f"This shop already has a bundle of {bundle_units} for "
                    f"{item.name} (id={item_id})"
                )

    # Check non-stacked items require bundle_units=1
    for line in lines:
        if line["action"] == "add":
            item = item_map[line["item_id"]]
            bundle_units = line.get("bundle_units", 1)
            if not item.is_stacked and bundle_units != 1:
                raise ChangeInvalid(f"Non-stacked items must have bundle size 1 (item {item.name})")
        elif line["action"] == "change":
            stock_id = line["stock_id"]
            stock_line = existing_map[stock_id]
            if "bundle_units" in line:
                if not stock_line.item.is_stacked and line["bundle_units"] != 1:
                    raise ChangeInvalid(
                        f"Non-stacked items must have bundle size 1 (item {stock_line.item.name})"
                    )

    # Check for duplicate lines in the proposal itself
    seen_add = set()
    for line in lines:
        if line["action"] == "add":
            key = (line["item_id"], line.get("bundle_units", 1))
            if key in seen_add:
                item = item_map[line["item_id"]]
                raise ChangeInvalid(
                    f"Duplicate add for {item.name} with bundle {key[1]} in this proposal"
                )
            seen_add.add(key)

    seen_change = set()
    for line in lines:
        if line["action"] == "change":
            if line["stock_id"] in seen_change:
                raise ChangeInvalid(
                    f"Duplicate change for stock_id {line['stock_id']} in this proposal"
                )
            seen_change.add(line["stock_id"])

    seen_remove = set()
    for line in lines:
        if line["action"] == "remove":
            if line["stock_id"] in seen_remove:
                raise ChangeInvalid(
                    f"Duplicate remove for stock_id {line['stock_id']} in this proposal"
                )
            seen_remove.add(line["stock_id"])

    # Check for conflicting actions on same stock line in proposal
    change_ids = set(change_stock_ids)
    remove_ids = set(remove_stock_ids)
    if change_ids & remove_ids:
        conflict = change_ids & remove_ids
        raise ChangeInvalid(
            f"Cannot both change and remove stock_id(s): {', '.join(map(str, conflict))}"
        )

    # Return cleaned data with normalized values (0 -> None for quantity, sell_percent, buy_percent)
    cleaned_lines = []
    for line in lines:
        cleaned_line = {"action": line["action"]}
        if line["action"] == "add":
            cleaned_line["item_id"] = line["item_id"]
            for field in ("bundle_units", "quantity", "sell_percent", "buy_percent"):
                if field in line:
                    cleaned_line[field] = _normalize_value(line[field], field)
        elif line["action"] in ("change", "remove"):
            cleaned_line["stock_id"] = line["stock_id"]
            for field in ("bundle_units", "quantity", "sell_percent", "buy_percent"):
                if field in line:
                    cleaned_line[field] = _normalize_value(line[field], field)
        cleaned_lines.append(cleaned_line)

    return {"shop_id": shop_id, "lines": cleaned_lines}


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state for all affected stock lines.

    Returns dict keyed by stock_id with the line's values at proposal time.
    For "add" lines, the stock_id doesn't exist yet, so we store the proposed values
    under a temporary key "add_<index>" for reference, and also record a mapping
    from the synthetic key to the proposed item_id and bundle_units for later matching.
    For "remove" lines, the snapshot includes "
    "action": "remove" and "item_id" to distinguish from changes.
    """
    from shops.models import Shop, ShopStock

    shop = Shop.objects.for_club(club).get(pk=cleaned["shop_id"])
    before = {}
    add_mapping = {}  # Maps synthetic key -> (item_id, bundle_units)

    # Snapshot existing lines that will be changed
    change_stock_ids = [line["stock_id"] for line in cleaned["lines"] if line["action"] == "change"]
    if change_stock_ids:
        existing = ShopStock.objects.filter(shop=shop, pk__in=change_stock_ids)
        for stock_line in existing:
            before[str(stock_line.pk)] = _snapshot_stock_line(stock_line)

    # Snapshot existing lines that will be removed (mark with action: remove and item_id)
    remove_stock_ids = [line["stock_id"] for line in cleaned["lines"] if line["action"] == "remove"]
    if remove_stock_ids:
        existing = ShopStock.objects.filter(shop=shop, pk__in=remove_stock_ids)
        for stock_line in existing:
            snap = _snapshot_stock_line(stock_line)
            snap["action"] = "remove"
            snap["item_id"] = stock_line.item_id
            before[str(stock_line.pk)] = snap

    # For "add" lines, store the proposed values under a synthetic key
    # Also build a mapping to match applied stock_ids later
    add_idx = 0
    for line in cleaned["lines"]:
        if line["action"] == "add":
            add_idx += 1
            key = f"add_{add_idx}"
            item_id = line["item_id"]
            bundle_units = line.get("bundle_units", 1)
            before[key] = {
                "action": "add",
                "item_id": item_id,
                "bundle_units": bundle_units,
                "quantity": line.get("quantity"),
                "sell_percent": line.get("sell_percent"),
                "buy_percent": line.get("buy_percent"),
            }
            add_mapping[key] = (item_id, bundle_units)

    # Store the add_mapping for use in undo
    before["_add_mapping"] = add_mapping

    return before


def _stock_fields(stock_line) -> dict:
    """Read the editable fields back from a ShopStock row (JSON safe)."""
    return {
        "quantity": stock_line.quantity,
        "bundle_units": stock_line.bundle_units,
        "sell_percent": stock_line.sell_percent,
        "buy_percent": stock_line.buy_percent,
    }


def apply(change, actor):
    """Apply all line changes in a single transaction.

    Re-checks:
    - Shop exists and belongs to club
    - Items exist and not retired (for add)
    - Stock lines exist (for change/remove)
    - No duplicate item+bundle on add
    - Non-stacked items have bundle_units=1

    Raises ChangeInvalid if any check fails.
    """
    from django.db import transaction

    from items.models import Item
    from shops.models import Shop, ShopStock

    payload = change.effective_payload
    shop_id = payload["shop_id"]
    lines = payload["lines"]

    with transaction.atomic():
        # Lock the shop row
        shop = Shop.objects.for_club(change.club).select_for_update().filter(pk=shop_id).first()
        if not shop:
            raise ChangeInvalid(f"No shop with id {shop_id} in this club")

        # Collect item_ids for "add" actions
        add_item_ids = [line["item_id"] for line in lines if line["action"] == "add"]
        if add_item_ids:
            items = Item.objects.for_club(change.club).filter(pk__in=add_item_ids)
            item_map = {item.pk: item for item in items}
            # Re-check unknown items
            for item_id in add_item_ids:
                if item_id not in item_map:
                    raise ChangeInvalid(f"Unknown item id {item_id}")
            # Re-check retired items
            for item_id in add_item_ids:
                if item_map[item_id].retired:
                    raise ChangeInvalid(f"Item {item_map[item_id].name} (id={item_id}) is retired")

        # Collect stock_ids for "change" and "remove" actions
        existing_stock_ids = [
            line["stock_id"] for line in lines if line["action"] in ("change", "remove")
        ]
        if existing_stock_ids:
            existing = ShopStock.objects.filter(
                shop=shop, pk__in=existing_stock_ids
            ).select_related("item")
            existing_map = {s.pk: s for s in existing}
            # Re-check missing stock lines
            for stock_id in existing_stock_ids:
                if stock_id not in existing_map:
                    raise ChangeInvalid(f"Stock line {stock_id} does not exist in this shop")

        # Stale check: compare snapshot with current DB values for change/remove lines
        before = change.before or {}
        stale_lines = []
        for line in lines:
            action = line["action"]
            stock_id = line.get("stock_id")
            if action == "change" and stock_id:
                stock_line = existing_map.get(stock_id)
                snap = before.get(str(stock_id))
                if stock_line and snap:
                    current = {
                        "quantity": stock_line.quantity,
                        "bundle_units": stock_line.bundle_units,
                        "sell_percent": stock_line.sell_percent,
                        "buy_percent": stock_line.buy_percent,
                    }
                    snapshot = {
                        "quantity": snap.get("quantity"),
                        "bundle_units": snap.get("bundle_units"),
                        "sell_percent": snap.get("sell_percent"),
                        "buy_percent": snap.get("buy_percent"),
                    }
                    if current != snapshot:
                        stale_lines.append(
                            f"stock_id {stock_id}: snapshot {snapshot} vs current {current}"
                        )
        if stale_lines:
            detail = "; ".join(stale_lines)
            raise ChangeInvalid(
                f"A shop stock line changed after this proposal was made. "
                f"Re-propose with current values. Details: {detail}"
            )

        # Re-check duplicates on "add" - same item + bundle_units in this shop
        for line in lines:
            if line["action"] == "add":
                item_id = line["item_id"]
                bundle_units = line.get("bundle_units", 1)
                if ShopStock.objects.filter(
                    shop=shop, item_id=item_id, bundle_units=bundle_units
                ).exists():
                    item = item_map[item_id]
                    raise ChangeInvalid(
                        f"This shop already has a bundle of {bundle_units} for "
                        f"{item.name} (id={item_id})"
                    )

        # Re-check non-stacked items require bundle_units=1
        for line in lines:
            if line["action"] == "add":
                item = item_map[line["item_id"]]
                bundle_units = line.get("bundle_units", 1)
                if not item.is_stacked and bundle_units != 1:
                    raise ChangeInvalid(
                        f"Non-stacked items must have bundle size 1 (item {item.name})"
                    )
            elif line["action"] == "change":
                stock_id = line["stock_id"]
                stock_line = existing_map[stock_id]
                if "bundle_units" in line:
                    if not stock_line.item.is_stacked and line["bundle_units"] != 1:
                        raise ChangeInvalid(
                            f"Non-stacked items must have bundle size 1 (item "
                            f"{stock_line.item.name})"
                        )

        # Apply changes
        applied = {}
        # Track which applied stock_ids correspond to add actions
        add_stock_ids = {}  # stock_id -> (item_id, bundle_units)

        for line in lines:
            action = line["action"]
            if action == "add":
                item_id = line["item_id"]
                item = item_map[item_id]
                bundle_units = line.get("bundle_units", 1)
                stock_line = ShopStock.objects.create(
                    shop=shop,
                    item=item,
                    bundle_units=bundle_units,
                    quantity=line.get("quantity"),
                    sell_percent=line.get("sell_percent"),
                    buy_percent=line.get("buy_percent"),
                )
                applied[str(stock_line.pk)] = _stock_fields(stock_line)
                add_stock_ids[str(stock_line.pk)] = (item_id, bundle_units)

            elif action == "change":
                stock_id = line["stock_id"]
                stock_line = existing_map[stock_id]
                if "quantity" in line:
                    stock_line.quantity = line["quantity"]
                if "bundle_units" in line:
                    stock_line.bundle_units = line["bundle_units"]
                if "sell_percent" in line:
                    stock_line.sell_percent = line["sell_percent"]
                if "buy_percent" in line:
                    stock_line.buy_percent = line["buy_percent"]
                stock_line.save()
                applied[str(stock_line.pk)] = _stock_fields(stock_line)

            elif action == "remove":
                stock_id = line["stock_id"]
                stock_line = existing_map[stock_id]
                # Store the before state for undo
                applied[str(stock_line.pk)] = _stock_fields(stock_line)
                stock_line.delete()

        # Store the add_stock_ids mapping in applied for undo to use
        applied["_add_stock_ids"] = add_stock_ids

        change.applied = applied
        change.target = shop
        return shop


def undo(change, actor) -> None:
    """Restore each line to its snapshot. Refuse if any line was edited after approval.

    Checks:
    - Only approved changes can be undone
    - Shop exists
    - For each line in applied:
      - If line was added: it must still exist and match applied values; delete it
      - If line was changed: it must still exist and match applied values; restore to before
      - If line was removed: it must not exist; recreate it with before values
    - If any line was edited after approval, raise ChangeNotUndoable with details
    """
    from shops.models import Shop, ShopStock

    from ..models import ProposedChange

    # 1. Only approved changes can be undone
    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    # 2. Lock the shop row
    shop = (
        Shop.objects.for_club(change.club).select_for_update().filter(pk=change.target_id).first()
    )
    if shop is None:
        raise ChangeNotUndoable("The shop no longer exists")

    before = change.before or {}
    applied = change.applied or {}

    # Get the add_stock_ids mapping from applied (new way) or build from before (old way)
    add_stock_ids = applied.pop("_add_stock_ids", {})
    if not add_stock_ids:
        # Fallback: build from before's _add_mapping
        before.get("_add_mapping", {})
        # We can't build this without knowing the actual stock_ids created
        # So we'll rely on the new way

    # Collect all real stock_ids from applied (exclude metadata keys)
    real_applied_keys = [k for k in applied.keys() if not k.startswith("_")]

    # Check current state of each affected stock line
    stock_ids_to_check = [int(k) for k in real_applied_keys if k.isdigit()]
    current_lines = ShopStock.objects.filter(shop=shop, pk__in=stock_ids_to_check)
    current_map = {str(s.pk): s for s in current_lines}

    edited_lines = []

    for applied_key in real_applied_keys:
        stock_id = int(applied_key)
        applied_val = applied[applied_key]
        current = current_map.get(applied_key)

        # Determine action type from before snapshot
        before_entry = before.get(applied_key)
        is_add = applied_key in add_stock_ids
        is_remove = before_entry and before_entry.get("action") == "remove"

        if is_add:
            # Was added: check if it still exists and matches applied
            if current is None:
                edited_lines.append(f"stock_id {stock_id} (added): was deleted after approval")
            else:
                current_fields = _stock_fields(current)
                if current_fields != applied_val:
                    edited_lines.append(f"stock_id {stock_id} (added): was edited after approval")
        elif is_remove:
            # Was removed: check if a line with same item_id and bundle_units was recreated
            if before_entry and "item_id" in before_entry:
                item_id = before_entry["item_id"]
                bundle_units = before_entry.get("bundle_units", 1)
                recreated = ShopStock.objects.filter(
                    shop=shop, item_id=item_id, bundle_units=bundle_units
                ).first()
                if recreated:
                    edited_lines.append(
                        f"stock_id {stock_id} (removed): was recreated after approval "
                        f"(new stock_id {recreated.pk})"
                    )
        else:
            # Was changed: check if it exists and matches applied
            if current is None:
                edited_lines.append(f"stock_id {stock_id} (changed): was deleted after approval")
            else:
                current_fields = _stock_fields(current)
                if current_fields != applied_val:
                    edited_lines.append(f"stock_id {stock_id} (changed): was edited after approval")

    if edited_lines:
        raise ChangeNotUndoable("Cannot undo: " + "; ".join(edited_lines))

    # 4. All checks passed, perform undo
    for applied_key in real_applied_keys:
        stock_id = int(applied_key)
        applied_val = applied[applied_key]
        before_entry = before.get(applied_key)
        current = current_map.get(applied_key)

        is_add = applied_key in add_stock_ids
        is_remove = before_entry and before_entry.get("action") == "remove"

        if is_add:
            # Was added: delete it
            if current:
                current.delete()
        elif is_remove:
            # Was removed: recreate it
            # The before entry for a remove has the full snapshot including item_id
            if before_entry and "item_id" in before_entry:
                item_id = before_entry["item_id"]
                ShopStock.objects.create(
                    shop=shop,
                    item_id=item_id,
                    bundle_units=before_entry["bundle_units"],
                    quantity=before_entry["quantity"],
                    sell_percent=before_entry["sell_percent"],
                    buy_percent=before_entry["buy_percent"],
                )
            else:
                # Should not happen, but guard
                raise ChangeNotUndoable(
                    f"Cannot undo remove for stock_id {stock_id}: missing item_id"
                )
        else:
            # Was changed: restore to before snapshot
            if current and before_entry:
                current.quantity = before_entry.get("quantity")
                current.bundle_units = before_entry.get("bundle_units", 1)
                current.sell_percent = before_entry.get("sell_percent")
                current.buy_percent = before_entry.get("buy_percent")
                current.save()


def _get_item_name(item_id, club):
    from items.models import Item

    item = Item.objects.for_club(club).filter(pk=item_id).first()
    return item.name if item else f"Unknown item ({item_id})"


def _resolve_item_ref_for_display(line, change):
    """Return a display string for item_ref or item_id in a stock line."""
    if "item_ref" in line:
        temp_id = line["item_ref"]
        if change.parent_id:
            sibling = change.parent.children.filter(temp_id=temp_id).first()
            if sibling:
                return (sibling.payload or {}).get("name", temp_id)
        return temp_id
    item_id = line.get("item_id")
    if item_id:
        return _get_item_name(item_id, change.club)
    return "?"


def _resolve_shop_ref_for_display(payload, change):
    """Return a display string for shop_ref or shop_id."""
    if "shop_ref" in payload:
        temp_id = payload["shop_ref"]
        if change.parent_id:
            sibling = change.parent.children.filter(temp_id=temp_id).first()
            if sibling:
                return (sibling.payload or {}).get("name", temp_id)
        return temp_id
    shop_id = payload.get("shop_id")
    if shop_id:
        from shops.models import Shop

        shop = Shop.objects.for_club(change.club).filter(pk=shop_id).first()
        if shop:
            return shop.name
        return f"shop {shop_id}"
    return "?"


def diff(change) -> list[DiffRow]:
    """Return a DiffRow per line change, showing before and after."""

    rows = []
    payload = change.effective_payload or {}
    before = change.before or {}


    # Process each line in order
    for line in payload.get("lines", []):
        action = line["action"]

        if action == "add":
            item_name = _resolve_item_ref_for_display(line, change)
            bundle_units = line.get("bundle_units", 1)

            # Before: nothing (new line)
            # After: the proposed values
            qty_after = line.get("quantity")
            qty_after_str = "unlimited" if qty_after is None else str(qty_after)
            sell_after = line.get("sell_percent")
            sell_after_str = "shop default" if sell_after is None else str(sell_after)
            buy_after = line.get("buy_percent")
            buy_after_str = "shop default" if buy_after is None else str(buy_after)

            rows.append(
                DiffRow(
                    label=f"Add {item_name} (bundle {bundle_units})",
                    before="—",
                    after=f"qty: {qty_after_str}, sell%: {sell_after_str}, buy%: {buy_after_str}",
                )
            )

        elif action == "change":
            stock_id = line["stock_id"]
            # Find before snapshot
            before_entry = before.get(str(stock_id), {})
            item_name = "Unknown"
            if before_entry and not before_entry.get("action"):
                # It's a change action, need to find the item
                from shops.models import ShopStock

                stock_line = ShopStock.objects.filter(pk=stock_id).select_related("item").first()
                if stock_line:
                    item_name = stock_line.item.name

            # Build before string
            if before_entry and not before_entry.get("action"):
                qty_before = before_entry.get("quantity")
                qty_before_str = "unlimited" if qty_before is None else str(qty_before)
                sell_before = before_entry.get("sell_percent")
                sell_before_str = "shop default" if sell_before is None else str(sell_before)
                buy_before = before_entry.get("buy_percent")
                buy_before_str = "shop default" if buy_before is None else str(buy_before)
                bundle_before = before_entry.get("bundle_units", 1)
                before_str = (
                    f"qty: {qty_before_str}, bundle: {bundle_before}, "
                    f"sell%: {sell_before_str}, buy%: {buy_before_str}"
                )
            else:
                before_str = "—"

            # Build after string
            qty_after = line.get("quantity")
            bundle_after = line.get("bundle_units")
            sell_after = line.get("sell_percent")
            buy_after = line.get("buy_percent")

            parts = []
            if qty_after is not None:
                qty_after_str = "unlimited" if qty_after is None else str(qty_after)
                parts.append(f"qty: {qty_after_str}")
            if bundle_after is not None:
                parts.append(f"bundle: {bundle_after}")
            if sell_after is not None:
                sell_after_str = "shop default" if sell_after is None else str(sell_after)
                parts.append(f"sell%: {sell_after_str}")
            if buy_after is not None:
                buy_after_str = "shop default" if buy_after is None else str(buy_after)
                parts.append(f"buy%: {buy_after_str}")

            after_str = ", ".join(parts) if parts else "—"

            rows.append(
                DiffRow(
                    label=f"Change {item_name} (stock_id {stock_id})",
                    before=before_str,
                    after=after_str,
                )
            )

        elif action == "remove":
            stock_id = line["stock_id"]
            before_entry = before.get(str(stock_id), {})
            item_name = "Unknown"
            if before_entry and before_entry.get("action") == "remove":
                from shops.models import ShopStock

                stock_line = ShopStock.objects.filter(pk=stock_id).select_related("item").first()
                if stock_line:
                    item_name = stock_line.item.name

            # Build before string
            if before_entry and before_entry.get("action") == "remove":
                qty_before = before_entry.get("quantity")
                qty_before_str = "unlimited" if qty_before is None else str(qty_before)
                sell_before = before_entry.get("sell_percent")
                sell_before_str = "shop default" if sell_before is None else str(sell_before)
                buy_before = before_entry.get("buy_percent")
                buy_before_str = "shop default" if buy_before is None else str(buy_before)
                bundle_before = before_entry.get("bundle_units", 1)
                before_str = (
                    f"qty: {qty_before_str}, bundle: {bundle_before}, "
                    f"sell%: {sell_before_str}, buy%: {buy_before_str}"
                )
            else:
                before_str = "—"

            rows.append(
                DiffRow(
                    label=f"Remove {item_name} (stock_id {stock_id})",
                    before=before_str,
                    after="— (removed)",
                )
            )

    return rows


shop_stock_update = ChangeKind(
    key="shop_stock_update",
    label="Update shop stock",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(shop_stock_update)
