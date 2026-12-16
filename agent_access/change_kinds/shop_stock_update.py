"""The shop_stock_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .shop_buy_list import buy_list_state, buy_mode_label, buy_rate_text
from .shop_enchantment_lines import (
    check_fresh as _check_enchantments_fresh,
)
from .shop_enchantment_lines import (
    check_generated,
    clean_enchantment_line_actions,
    lines_state,
    snapshot_lines,
    undo_lines,
    write_lines,
)
from .shop_enchantment_lines import (
    diff_rows as _enchantment_rows,
)

MAX_LINES = 50
VALID_ACTIONS = {"add", "change", "remove"}


def _validate_line(line: dict, idx: int) -> None:
    """Validate a single line change dict."""
    action = line.get("action")
    if action not in VALID_ACTIONS:
        msg = f"Line {idx}: invalid action '{action}'. Must be one of: add, change, remove"
        raise ChangeInvalid(msg)

    if action == "add":
        _validate_add_target(line, idx)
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


def _validate_add_target(line: dict, idx: int) -> None:
    """An add line names an item, or a base item plus an enchantment (plus a choice)."""
    has_item = "item_id" in line
    base_keys = {"base_item_id", "enchantment_id", "choice"} & set(line)
    if has_item and base_keys:
        raise ChangeInvalid(
            f"Line {idx}: give item_id, or base_item_id with enchantment_id, not both"
        )
    if not has_item and not base_keys:
        raise ChangeInvalid(
            f"Line {idx}: 'add' requires item_id, or base_item_id with enchantment_id"
        )
    if base_keys:
        if "base_item_id" not in line or "enchantment_id" not in line:
            raise ChangeInvalid(f"Line {idx}: base_item_id and enchantment_id go together")
        for field in ("base_item_id", "enchantment_id"):
            if isinstance(line[field], bool) or not isinstance(line[field], int):
                raise ChangeInvalid(f"Line {idx}: {field} must be an integer")
        if not isinstance(line.get("choice", ""), str):
            raise ChangeInvalid(f"Line {idx}: choice must be text")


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
    - lines: list of line changes (max 50)
    - buy_mode: everything | whitelist | stocked (optional)
    - buy_list: add/change/remove actions on the buy list (optional, max 50)
    - enchantment_lines: add/change/remove actions on the shop's enchantment
      lines, keyed by enchantment_id (optional, max 50)
    At least one of lines, buy_mode, buy_list and enchantment_lines is required.
    Every problem is reported at once in ``errors``.
    - note: str (optional, max 2000)

    Each line is one of:
    - add: {action: "add", item_id: int | base_item_id: int + enchantment_id: int
      + choice?: str, bundle_units?: int, quantity?: int|null,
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
    from shops.models import Shop

    from .shop_buy_list import (
        clean_buy_list_actions,
        clean_buy_mode,
    )

    if "shop_id" not in raw:
        raise ChangeInvalid("shop_id is required")
    shop_id = raw["shop_id"]
    if not isinstance(shop_id, int):
        raise ChangeInvalid("shop_id must be an integer")

    lines = raw.get("lines") or None
    buy_mode = raw.get("buy_mode")
    buy_list = raw.get("buy_list") or None
    ench_actions = raw.get("enchantment_lines") or None
    if lines is None and buy_mode is None and buy_list is None and ench_actions is None:
        raise ChangeInvalid(
            "lines is required unless buy_mode, buy_list or enchantment_lines is given."
        )

    errors = {}
    if lines is not None:
        if not isinstance(lines, list):
            errors["lines"] = "lines must be a list"
        else:
            try:
                if len(lines) > MAX_LINES:
                    raise ChangeInvalid(f"At most {MAX_LINES} lines allowed per proposal")
                for idx, line in enumerate(lines):
                    _validate_line(line, idx)
            except ChangeInvalid as exc:
                errors["lines"] = str(exc)
    if buy_mode is not None:
        clean_buy_mode(buy_mode, errors)

    shop = Shop.objects.for_club(club).filter(pk=shop_id).first()
    if not shop:
        errors["shop_id"] = f"No shop with id {shop_id} in this club"
    elif lines is not None and "lines" not in errors:
        try:
            _check_lines(club, shop, lines)
        except ChangeInvalid as exc:
            errors["lines"] = str(exc)

    cleaned_actions = None
    if buy_list is not None:
        cleaned_actions = clean_buy_list_actions(club, shop, buy_list, errors)
    cleaned_ench = None
    if ench_actions is not None:
        cleaned_ench = clean_enchantment_line_actions(club, shop, ench_actions, errors)

    if errors:
        raise ChangeInvalid(next(iter(errors.values())), errors=errors)

    cleaned = {"shop_id": shop_id}
    if lines is not None:
        cleaned["lines"] = _clean_lines(lines)
    if buy_mode is not None:
        cleaned["buy_mode"] = buy_mode
    if cleaned_actions is not None:
        cleaned["buy_list"] = cleaned_actions
    if cleaned_ench is not None:
        cleaned["enchantment_lines"] = cleaned_ench
    return cleaned


def _gen_parts(club, line):
    """Load the base item and enchantment of a base-plus-enchantment line."""
    from items.models import Enchantment, Item

    base = Item.objects.for_club(club).filter(pk=line["base_item_id"]).first()
    if base is None:
        raise ChangeInvalid(f"Unknown base_item_id {line['base_item_id']}")
    ench = Enchantment.objects.for_club(club).filter(pk=line["enchantment_id"]).first()
    if ench is None:
        raise ChangeInvalid(
            f"Unknown enchantment_id {line['enchantment_id']}. Use list_enchantments to find ids."
        )
    return base, ench


def _add_info(club, line, item_map):
    """Return ``(item or None, is_stacked, name, key)`` for an add line.

    The item is None for a base line whose generated item does not exist yet.
    """
    from items.enchanting import generated_name

    bundle_units = line.get("bundle_units", 1)
    if "item_id" in line:
        item = item_map[line["item_id"]]
        return item, item.is_stacked, item.name, ("item", item.pk, bundle_units)
    base, ench = _gen_parts(club, line)
    existing, choice = check_generated(base, ench, line.get("choice", ""))
    key = (
        ("item", existing.pk, bundle_units)
        if existing
        else ("gen", base.pk, ench.pk, choice, bundle_units)
    )
    return existing, base.is_stacked, generated_name(base, ench, choice), key


def _check_add(shop, line, item, is_stacked, name) -> None:
    """Refuse a duplicate item+bundle line or a non-stacked bundle on an add line."""
    from shops.models import ShopStock

    bundle_units = line.get("bundle_units", 1)
    if (
        item is not None
        and ShopStock.objects.filter(shop=shop, item=item, bundle_units=bundle_units).exists()
    ):
        raise ChangeInvalid(
            f"This shop already has a bundle of {bundle_units} for {name} (id={item.pk})"
        )
    if not is_stacked and bundle_units != 1:
        raise ChangeInvalid(f"Non-stacked items must have bundle size 1 (item {name})")


def _check_lines(club, shop, lines) -> None:
    """Run the checks that need the shop. Raise ChangeInvalid on the first problem."""
    from items.models import Item
    from shops.models import ShopStock

    # Collect item_ids for "add" actions
    add_item_ids = [
        line["item_id"] for line in lines if line["action"] == "add" and "item_id" in line
    ]
    item_map = {}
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
    existing_map = {}
    if all_existing_stock_ids:
        existing = ShopStock.objects.filter(
            shop=shop, pk__in=all_existing_stock_ids
        ).select_related("item")
        existing_map = {s.pk: s for s in existing}
        # Check missing stock lines
        for stock_id in all_existing_stock_ids:
            if stock_id not in existing_map:
                raise ChangeInvalid(f"Stock line {stock_id} does not exist in this shop")

    # Check duplicates and bundle sizes on "add", and duplicates inside the proposal
    seen_add = set()
    for line in lines:
        if line["action"] == "add":
            item, is_stacked, name, key = _add_info(club, line, item_map)
            _check_add(shop, line, item, is_stacked, name)
            if key in seen_add:
                raise ChangeInvalid(
                    f"Duplicate add for {name} with bundle {line.get('bundle_units', 1)} "
                    "in this proposal"
                )
            seen_add.add(key)
        elif line["action"] == "change" and "bundle_units" in line:
            stock_line = existing_map[line["stock_id"]]
            if not stock_line.item.is_stacked and line["bundle_units"] != 1:
                raise ChangeInvalid(
                    f"Non-stacked items must have bundle size 1 (item {stock_line.item.name})"
                )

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


def _clean_lines(lines) -> list:
    """Return the lines with normalized values (0 -> None for quantity and percents)."""
    cleaned_lines = []
    for line in lines:
        cleaned_line = {"action": line["action"]}
        if line["action"] == "add":
            if "item_id" in line:
                cleaned_line["item_id"] = line["item_id"]
            else:
                cleaned_line["base_item_id"] = line["base_item_id"]
                cleaned_line["enchantment_id"] = line["enchantment_id"]
                cleaned_line["choice"] = line.get("choice", "").strip()
            for field in ("bundle_units", "quantity", "sell_percent", "buy_percent"):
                if field in line:
                    cleaned_line[field] = _normalize_value(line[field], field)
        elif line["action"] in ("change", "remove"):
            cleaned_line["stock_id"] = line["stock_id"]
            for field in ("bundle_units", "quantity", "sell_percent", "buy_percent"):
                if field in line:
                    cleaned_line[field] = _normalize_value(line[field], field)
        cleaned_lines.append(cleaned_line)

    return cleaned_lines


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
    change_stock_ids = [
        line["stock_id"] for line in cleaned.get("lines", []) if line["action"] == "change"
    ]
    if change_stock_ids:
        existing = ShopStock.objects.filter(shop=shop, pk__in=change_stock_ids)
        for stock_line in existing:
            before[str(stock_line.pk)] = _snapshot_stock_line(stock_line)

    # Snapshot existing lines that will be removed (mark with action: remove and item_id)
    remove_stock_ids = [
        line["stock_id"] for line in cleaned.get("lines", []) if line["action"] == "remove"
    ]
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
    for line in cleaned.get("lines", []):
        if line["action"] == "add":
            add_idx += 1
            key = f"add_{add_idx}"
            item_id = line.get("item_id")
            bundle_units = line.get("bundle_units", 1)
            before[key] = {
                "action": "add",
                "item_id": item_id,
                "bundle_units": bundle_units,
                "quantity": line.get("quantity"),
                "sell_percent": line.get("sell_percent"),
                "buy_percent": line.get("buy_percent"),
            }
            if item_id is None:
                for field in ("base_item_id", "enchantment_id", "choice"):
                    before[key][field] = line[field]
            add_mapping[key] = (item_id, bundle_units)

    # Store the add_mapping for use in undo
    before["_add_mapping"] = add_mapping

    if "buy_mode" in cleaned or "buy_list" in cleaned:
        before["_buy"] = {
            "mode": shop.buy_mode,
            "entries": [_live_entry_percent(shop, a) for a in cleaned.get("buy_list", [])],
        }
    if "enchantment_lines" in cleaned:
        before["_enchantment_lines"] = snapshot_lines(shop, cleaned["enchantment_lines"])

    return before


def _live_entry(shop, action):
    """Return the shop's buy entry row for one cleaned action, or None."""
    if "item_id" in action:
        return shop.buy_entries.filter(item_id=action["item_id"]).first()
    from items.models import ItemTag, tag_named

    return shop.buy_tag_entries.filter(
        tag__in=tag_named(ItemTag.objects.for_club(shop.club), action["tag"])
    ).first()


def _live_entry_percent(shop, action) -> dict:
    entry = _live_entry(shop, action)
    return {"exists": entry is not None, "buy_percent": entry.buy_percent if entry else None}


_STALE_BUY = (
    "The shop's buy mode or buy list changed after this proposal was made. "
    "Re-propose with current values."
)


def _resolve_buy_target(club, action):
    """Re-resolve the item or tag of a buy action. Raise ChangeInvalid when gone or retired."""
    from items.models import Item, ItemTag, tag_named

    if "item_id" in action:
        target = Item.objects.for_club(club).filter(pk=action["item_id"]).first()
        name = f"item id={action['item_id']}"
    else:
        target = tag_named(ItemTag.objects.for_club(club), action["tag"]).first()
        name = f'tag "{action["tag"]}"'
    if target is None:
        raise ChangeInvalid(f"The {name} no longer exists")
    if target.retired and action["action"] != "remove":
        raise ChangeInvalid(f"The {name} is retired")
    return target


def _check_buy_fresh(change, shop, payload) -> list:
    """Check the buy mode and entries against the snapshot. Return the resolved targets."""
    snap = (change.before or {}).get("_buy")
    actions = payload.get("buy_list") or []
    if "buy_mode" in payload and snap and shop.buy_mode != snap["mode"]:
        raise ChangeInvalid(_STALE_BUY)
    targets = []
    for idx, action in enumerate(actions):
        target = _resolve_buy_target(change.club, action)
        live = _live_entry_percent(shop, action)
        saved = snap["entries"][idx] if snap and idx < len(snap["entries"]) else None
        if saved is not None:
            if live != saved:
                raise ChangeInvalid(_STALE_BUY)
        elif (action["action"] == "add") == live["exists"]:
            raise ChangeInvalid(_STALE_BUY)
        targets.append((target, live))
    return targets


def _write_buy(shop, payload, targets) -> dict:
    """Write the mode and entries. Return the undo record."""
    from shops.models import ShopBuyEntry, ShopBuyTagEntry

    mode_before = shop.buy_mode
    new_mode = payload.get("buy_mode")
    if new_mode is not None and new_mode != mode_before:
        shop.buy_mode = new_mode
        shop.save(update_fields=["buy_mode"])
    records = []
    for action, (target, live) in zip(payload.get("buy_list") or [], targets, strict=True):
        is_item = "item_id" in action
        model = ShopBuyEntry if is_item else ShopBuyTagEntry
        field = "item" if is_item else "tag"
        lookup = {"shop": shop, field: target}
        if action["action"] == "remove":
            model.objects.filter(**lookup).delete()
        else:
            model.objects.update_or_create(
                **lookup, defaults={"buy_percent": action.get("buy_percent")}
            )
        records.append(
            {
                "item_id" if is_item else "tag_id": target.pk,
                "existed": live["exists"],
                "buy_percent": live["buy_percent"],
            }
        )
    return {
        "mode_before": mode_before,
        "mode_changed": shop.buy_mode != mode_before,
        "entries": records,
        "state": {"mode": shop.buy_mode, "list": buy_list_state(shop)},
    }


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

    from items.enchanting import EnchantingError, get_or_create_generated_item
    from items.models import Item
    from shops.models import Shop, ShopStock

    from .enchantment import enchanting_error_to_invalid

    payload = change.effective_payload
    shop_id = payload["shop_id"]
    lines = payload.get("lines") or []

    with transaction.atomic():
        # Lock the shop row
        shop = Shop.objects.for_club(change.club).select_for_update().filter(pk=shop_id).first()
        if not shop:
            raise ChangeInvalid(f"No shop with id {shop_id} in this club")

        # Collect item_ids for "add" actions
        add_item_ids = [
            line["item_id"] for line in lines if line["action"] == "add" and "item_id" in line
        ]
        item_map = {}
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
        existing_map = {}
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

        # Resolve each add line to its item, making a generated item when needed.
        # Re-check duplicates on "add" and non-stacked bundle sizes.
        add_items = {}
        for idx, line in enumerate(lines):
            if line["action"] == "add":
                if "item_id" in line:
                    item = item_map[line["item_id"]]
                else:
                    base, ench = _gen_parts(change.club, line)
                    try:
                        item = get_or_create_generated_item(
                            base, ench, line.get("choice", ""), actor=actor
                        )
                    except EnchantingError as exc:
                        raise enchanting_error_to_invalid(exc) from exc
                add_items[idx] = item
                _check_add(shop, line, item, item.is_stacked, item.name)
            elif line["action"] == "change" and "bundle_units" in line:
                stock_line = existing_map[line["stock_id"]]
                if not stock_line.item.is_stacked and line["bundle_units"] != 1:
                    raise ChangeInvalid(
                        f"Non-stacked items must have bundle size 1 (item {stock_line.item.name})"
                    )

        buy_targets = _check_buy_fresh(change, shop, payload)
        ench_actions = payload.get("enchantment_lines") or []
        ench_targets = _check_enchantments_fresh(
            change.club, shop, ench_actions, (change.before or {}).get("_enchantment_lines")
        )

        # Apply changes
        applied = {}
        # Track which applied stock_ids correspond to add actions
        add_stock_ids = {}  # stock_id -> (item_id, bundle_units)

        for idx, line in enumerate(lines):
            action = line["action"]
            if action == "add":
                item = add_items[idx]
                item_id = item.pk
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
        if "buy_mode" in payload or "buy_list" in payload:
            applied["_buy"] = _write_buy(shop, payload, buy_targets)
        if ench_actions:
            applied["_enchantment_lines"] = write_lines(shop, ench_actions, ench_targets)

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
    buy = applied.get("_buy")
    ench = applied.get("_enchantment_lines")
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

    if buy is not None and buy["state"] != {
        "mode": shop.buy_mode,
        "list": buy_list_state(shop),
    }:
        edited_lines.append("the buy mode or buy list changed after approval")

    if ench is not None and ench["state"] != lines_state(shop):
        edited_lines.append("the enchantment lines changed after approval")

    if edited_lines:
        raise ChangeNotUndoable("Cannot undo: " + "; ".join(edited_lines))

    if ench is not None:
        undo_lines(shop, ench)
    if buy is not None:
        _undo_buy(shop, buy)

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


def _undo_buy(shop, buy) -> None:
    from shops.models import ShopBuyEntry, ShopBuyTagEntry

    if buy["mode_changed"]:
        shop.buy_mode = buy["mode_before"]
        shop.save(update_fields=["buy_mode"])
    for rec in reversed(buy["entries"]):
        is_item = "item_id" in rec
        model = ShopBuyEntry if is_item else ShopBuyTagEntry
        lookup = {
            "shop": shop,
            ("item_id" if is_item else "tag_id"): rec["item_id" if is_item else "tag_id"],
        }
        if rec["existed"]:
            model.objects.update_or_create(**lookup, defaults={"buy_percent": rec["buy_percent"]})
        else:
            model.objects.filter(**lookup).delete()


def _get_item_name(item_id, club):
    from items.models import Item

    item = Item.objects.for_club(club).filter(pk=item_id).first()
    return item.name if item else f"Unknown item ({item_id})"


def _resolve_item_ref_for_display(line, change):
    """Return a display string for item_ref or item_id in a stock line."""
    if "base_item_id" in line or "base_item_ref" in line:
        return _generated_display(line, change)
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


def _generated_display(line, change) -> str:
    """Name of the item a base-plus-enchantment line makes, or its refs while they are temp ids."""
    from items.enchanting import generated_name
    from items.models import Enchantment, Item

    def sibling_name(ref, field):
        sibling = change.parent.children.filter(temp_id=ref).first() if change.parent_id else None
        return (sibling.payload or {}).get(field, ref) if sibling else ref

    base = Item.objects.filter(pk=line["base_item_id"]).first() if "base_item_id" in line else None
    ench = (
        Enchantment.objects.filter(pk=line["enchantment_id"]).first()
        if "enchantment_id" in line
        else None
    )
    if base and ench:
        return generated_name(base, ench, line.get("choice", ""))
    base_name = base.name if base else sibling_name(line.get("base_item_ref"), "name")
    ench_name = (
        ench.name_pattern if ench else sibling_name(line.get("enchantment_ref"), "name_pattern")
    )
    return f"{base_name} + {ench_name}"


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

    rows.extend(_buy_rows(change, payload, before))
    rows.extend(
        _enchantment_rows(
            change, payload.get("enchantment_lines") or [], before.get("_enchantment_lines")
        )
    )
    return rows


def _buy_rows(change, payload, before) -> list[DiffRow]:
    from items.models import Item

    rows = []
    snap = before.get("_buy") or {}
    if "buy_mode" in payload:
        old = snap.get("mode")
        rows.append(
            DiffRow(
                label="Buy mode",
                before=buy_mode_label(old) if old else "—",
                after=buy_mode_label(payload["buy_mode"]),
            )
        )
    actions = payload.get("buy_list") or []
    ids = [a["item_id"] for a in actions if "item_id" in a]
    names = dict(Item.objects.filter(pk__in=ids).values_list("pk", "name")) if ids else {}
    saved = snap.get("entries") or []
    for idx, action in enumerate(actions):
        if "item_id" in action:
            who = f"{names.get(action['item_id'], 'item ' + str(action['item_id']))} (item)"
        else:
            who = f"{action['tag']} (tag)"
        old = saved[idx] if idx < len(saved) else None
        if old and old["exists"]:
            before_text = buy_rate_text(old["buy_percent"])
        else:
            before_text = "—"
        if action["action"] == "remove":
            after_text = "— (removed)"
        else:
            after_text = buy_rate_text(action.get("buy_percent"))
        rows.append(
            DiffRow(
                label=f"Buy list: {action['action']} {who}", before=before_text, after=after_text
            )
        )
    return rows


shop_stock_update = ChangeKind(
    key="shop_stock_update",
    label="Update shop stock",
    feature="shops",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(shop_stock_update)
