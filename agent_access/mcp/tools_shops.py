"""Agent tools: read shops and propose a new shop.

A proposal never creates a Shop. A club admin must approve it first.
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp.limits import (
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
    MAX_STOCK_LINES,
    MAX_TEXT,
)
from shops.models import MAX_DEPARTMENTS, Shop

from ._common import (
    serialize_change,
    submit_proposal,
)
from .server import ToolError, agent_tool

# Serializer: minimal key set (no before_applied, no note_created, no format_coins)
_serialize_change = partial(serialize_change)


@agent_tool(read_only=True, feature="shops")
def list_shops(ctx) -> dict[str, Any]:
    """List all shops in this club. Stock is left to get_shop (keeps list small)."""
    shops = Shop.objects.for_club(ctx.club).order_by("name", "keeper_name", "id")
    return {
        "shops": [
            {
                "shop_id": s.pk,
                "name": s.name,
                "description": s.description,
                "keeper_name": s.keeper_name,
                "keeper_description": s.keeper_description,
                "sell_percent": s.sell_percent,
                "buy_percent": s.buy_percent,
                "buy_mode": s.buy_mode,
                "color": s.color,
                "silhouette": s.silhouette,
                "building": s.building,
                "street_position": s.street_position,
                "symbol": s.symbol,
            }
            for s in shops
        ]
    }


@agent_tool(read_only=True, feature="shops")
def get_shop(ctx, shop_id: int) -> dict[str, Any]:
    """Get a single shop by id, including its stock and departments.

    Returns only shops in this club. Each stock row includes `stock_id`
    (the ShopStock primary key), which is required for the
    `propose_shop_stock` tool's change and remove actions.

    Departments are returned as an ordered list of tag names (empty if none).

    `buy_mode` is everything, whitelist or stocked. `buy_list` holds the saved
    buy entries: item entries first (`item_id`, `item_name`, `buy_percent`),
    then tag entries (`tag`, `buy_percent`). A null `buy_percent` means the
    shop rate. `propose_shop_stock` changes the list by item_id or tag name.

    `enchantment_lines` lists the enchantments the shop offers: `enchantment_id`,
    `name_pattern`, `retired`, `quantity` (null is unlimited) and the sell and
    buy percents (null is the shop rate). `propose_shop_stock` changes them by
    enchantment_id.
    """
    shop = Shop.objects.for_club(ctx.club).filter(pk=shop_id).first()
    if not shop:
        raise ToolError(f"No shop with id {shop_id} in this club.")
    stock_rows = shop.stock.select_related("item").order_by("item__name", "bundle_units")
    from shops.departments import department_tag_names

    buy_list = [
        {
            "item_id": entry.item_id,
            "item_name": entry.item.name,
            "buy_percent": entry.buy_percent,
        }
        for entry in sorted(shop.buy_entries.select_related("item"), key=lambda e: e.item.name)
    ]
    buy_list += [
        {"tag": entry.tag.name, "buy_percent": entry.buy_percent}
        for entry in sorted(shop.buy_tag_entries.select_related("tag"), key=lambda e: e.tag.name)
    ]

    return {
        "shop_id": shop.pk,
        "name": shop.name,
        "description": shop.description,
        "keeper_name": shop.keeper_name,
        "keeper_description": shop.keeper_description,
        "sell_percent": shop.sell_percent,
        "buy_percent": shop.buy_percent,
        "color": shop.color,
        "silhouette": shop.silhouette,
        "building": shop.building,
        "street_position": shop.street_position,
        "symbol": shop.symbol,
        "departments": department_tag_names(shop),
        "buy_mode": shop.buy_mode,
        "buy_list": buy_list,
        "enchantment_lines": [
            {
                "enchantment_id": line.enchantment_id,
                "name_pattern": line.enchantment.name_pattern,
                "retired": line.enchantment.retired,
                "quantity": line.quantity,
                "sell_percent": line.sell_percent,
                "buy_percent": line.buy_percent,
            }
            for line in sorted(
                shop.enchantment_lines.select_related("enchantment"),
                key=lambda e: e.enchantment.name_pattern,
            )
        ],
        "stock": [
            {
                "stock_id": row.pk,
                "item_id": row.item_id,
                "item_name": row.item.name,
                "quantity": row.quantity,
                "bundle_units": row.bundle_units,
                "sell_percent": row.sell_percent,
                "buy_percent": row.buy_percent,
            }
            for row in stock_rows
        ],
    }


@agent_tool(feature="shops")
def propose_shop(
    ctx,
    mcp_ctx: Context,
    name: str,
    description: str = "",
    keeper_name: str = "",
    keeper_description: str = "",
    sell_percent: int | None = None,
    buy_percent: int | None = None,
    color: str = "",
    silhouette: str = "",
    building: str = "",
    street_position: int | None = None,
    symbol: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    departments: list[str] | None = None,
    buy_mode: str | None = None,
    buy_list: list[dict[str, Any]] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new shop. It is not usable until a club admin approves it.

    Never creates a shop; a club admin must approve it first.

    Optionally pass start_date and end_date (ISO YYYY-MM-DD) to open and close
    the shop as a one-shop rotation named after the shop. When approved, the
    shop and its rotation are created in one transaction. end_date must not be
    before start_date, and end_date requires start_date. Both dates are
    inclusive: the shop is open on the start date and on the end date.

    With no dates, no rotation is made, so the shop will not show on the street
    or agenda until a rotation holds it.

    Optionally pass ``departments``, an ordered list of club item tag names
    (at most 12), matched case-insensitively after trimming. Unknown, retired,
    repeated or too many names are refused with a clear message. Nothing is
    stored until a club admin approves the proposal; approval writes the
    department rows.

    Optionally pass ``buy_mode``: ``everything`` (the default; the shop buys any
    item), ``whitelist`` (only items on the buy list; an empty list buys
    nothing) or ``stocked`` (items in stock plus the buy list). Pass
    ``buy_list``, a list of at most 50 entries, each ``{"item_id": int}`` or
    ``{"tag": "<club item tag name>"}`` with an optional ``buy_percent``
    (0-1000, or null for the shop rate). Entries are kept in every mode.
    Bad entries are refused together in one message. Nothing is stored until a
    club admin approves the proposal.

    Refused if an active shop in this club already has this name (case-insensitive).
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    Limits: name 200 chars, description/keeper text 5000 chars, note 2000 chars.
    At most 20 pending shop_create proposals per connection.

    For a shop that uses items proposed in the same bundle, use `propose_bundle`
    with `shops` and `stock` instead.

    A blank color becomes parchment, a blank silhouette becomes hooded_trader, and
    a blank building becomes general_store. The allowed color, silhouette and
    building values (with labels) are listed in `describe_mcp` `allowed_values`
    under shop_colors, shop_silhouettes and shop_buildings. None of these fields
    is required.

    Units: sell_percent and buy_percent are percent (0-1000, 100 = 100%).
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    for label, text in (
        ("description", description),
        ("keeper_description", keeper_description),
    ):
        if len(text or "") > MAX_TEXT:
            raise ToolError(f"{label} must be at most {MAX_TEXT} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")
    if departments is not None:
        if not isinstance(departments, list) or any(
            not isinstance(name, str) for name in departments
        ):
            raise ToolError("departments must be a list of names.")
        if len(departments) > MAX_DEPARTMENTS:
            raise ToolError(f"A shop can have at most {MAX_DEPARTMENTS} departments.")

    # Build raw from only non-empty/non-None args so ShopForm and model defaults fill the rest
    raw = {"name": name}
    if description:
        raw["description"] = description
    if keeper_name:
        raw["keeper_name"] = keeper_name
    if keeper_description:
        raw["keeper_description"] = keeper_description
    if sell_percent is not None:
        raw["sell_percent"] = sell_percent
    if buy_percent is not None:
        raw["buy_percent"] = buy_percent
    if color:
        raw["color"] = color
    if silhouette:
        raw["silhouette"] = silhouette
    if building:
        raw["building"] = building
    if street_position is not None:
        raw["street_position"] = street_position
    if symbol:
        raw["symbol"] = symbol
    if start_date:
        raw["start_date"] = start_date
    if end_date:
        raw["end_date"] = end_date
    if departments:
        raw["departments"] = departments
    if buy_mode is not None:
        raw["buy_mode"] = buy_mode
    if buy_list is not None:
        raw["buy_list"] = buy_list

    return submit_proposal(
        ctx,
        mcp_ctx,
        "shop_create",
        "shop",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


@agent_tool(feature="shops")
def propose_shop_stock(
    ctx,
    mcp_ctx: Context,
    shop_id: int,
    lines: list[dict[str, Any]] | None = None,
    buy_mode: str | None = None,
    buy_list: list[dict[str, Any]] | None = None,
    enchantment_lines: list[dict[str, Any]] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose changes to an existing shop's stock. A club admin must approve it.

    `shop_id`: the shop to modify.
    `lines`: list of line changes (max 50). Each line is one of:
      - Add:    {"action": "add", "item_id": int, "bundle_units"?: int, "quantity"?: int|null,
                 "sell_percent"?: int, "buy_percent"?: int}
      - Change: {"action": "change", "stock_id": int, "bundle_units"?: int,
                 "quantity"?: int|null, "sell_percent"?: int, "buy_percent"?: int}
      - Remove: {"action": "remove", "stock_id": int}
      An add line can stock an enchanted item by base plus enchantment instead of
      item_id: {"action": "add", "base_item_id": int, "enchantment_id": int,
      "choice"?: str, ...}. Approval makes or reuses the generated item.
    `enchantment_lines`: optional list of actions on the shop's enchantment lines
      (max 50), keyed by enchantment_id. Use `list_enchantments` for ids.
      - Add:    {"action": "add", "enchantment_id": int, "quantity"?: int|null,
                 "sell_percent"?: int, "buy_percent"?: int}
      - Change: {"action": "change", "enchantment_id": int, "quantity"?: int|null,
                 "sell_percent"?: int, "buy_percent"?: int}
      - Remove: {"action": "remove", "enchantment_id": int}
      A null quantity means unlimited. Percents are 0-1000. Retired or other-club
      enchantments and duplicate lines are refused.
    `buy_mode`: optional new buy mode: everything, whitelist or stocked.
    `buy_list`: optional list of buy list actions (max 50). Each is one of:
      - Add:    {"action": "add", "item_id": int | "tag": str, "buy_percent"?: int|null}
      - Change: {"action": "change", "item_id": int | "tag": str, "buy_percent": int|null}
      - Remove: {"action": "remove", "item_id": int | "tag": str}
    Buy list entries are keyed by item_id or tag name, not stock_id. Use
    `get_shop` to see the current buy_mode and buy_list. A null buy_percent
    means the shop rate. Give at least one of `lines`, `buy_mode`, `buy_list` or
    `enchantment_lines`.
    `note`: optional note for the club admin (max 2000 chars).
    `idempotency_key`: optional key to deduplicate proposals (max 200 chars).

    Validation:
    - Unknown items -> refused
    - Retired items -> refused
    - Duplicate item+bundle_units in shop on "add" -> refused
    - Stock line doesn't exist on "change"/"remove" -> refused
    - Non-stacked items must have bundle_units=1
    - Percents must be 0-1000 (percent, 100 = 100%)
    - bundle_units must be >= 1
    - quantity 0 or null means unlimited

    Use `search_items` to get item_ids. Use `get_shop` to get stock_ids for existing lines.

    For stock that uses items proposed in the same bundle, use `propose_bundle`
    with `shops` and `stock` instead.

    Units: sell_percent and buy_percent are percent (0-1000, 100 = 100%).
    """
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")
    if not isinstance(shop_id, int):
        raise ToolError("shop_id must be an integer.")
    if not lines and buy_mode is None and buy_list is None and enchantment_lines is None:
        raise ToolError("Give at least one of lines, buy_mode or buy_list (or enchantment_lines).")
    lines = lines if lines is not None else []
    if not isinstance(lines, list):
        raise ToolError("lines must be a list.")
    if len(lines) > MAX_STOCK_LINES:
        raise ToolError(f"At most {MAX_STOCK_LINES} lines allowed per proposal.")

    # Validate each line structure
    valid_actions = {"add", "change", "remove"}
    for idx, line in enumerate(lines):
        if not isinstance(line, dict):
            raise ToolError(f"Line {idx}: must be an object.")
        action = line.get("action")
        if action not in valid_actions:
            msg = f"Line {idx}: invalid action '{action}'. Must be one of: add, change, remove"
            raise ToolError(msg)
        if action == "add":
            if "item_id" not in line and not ("base_item_id" in line and "enchantment_id" in line):
                raise ToolError(
                    f"Line {idx}: 'add' requires item_id, or base_item_id with enchantment_id"
                )
            for key in ("item_id", "base_item_id", "enchantment_id"):
                if key in line and not isinstance(line[key], int):
                    raise ToolError(f"Line {idx}: {key} must be an integer")
        elif action in ("change", "remove"):
            if "stock_id" not in line:
                raise ToolError(f"Line {idx}: '{action}' requires stock_id")
            if not isinstance(line["stock_id"], int):
                raise ToolError(f"Line {idx}: stock_id must be an integer")
        # Validate optional numeric fields
        for field in ("bundle_units", "quantity", "sell_percent", "buy_percent"):
            if field in line and line[field] is not None:
                if not isinstance(line[field], int):
                    raise ToolError(f"Line {idx}: {field} must be an integer")
                if field == "bundle_units" and line[field] < 1:
                    raise ToolError(f"Line {idx}: bundle_units must be at least 1")
                if field == "quantity" and line[field] < 0:
                    raise ToolError(f"Line {idx}: quantity must be 0 or more")
                if field in ("sell_percent", "buy_percent") and not (0 <= line[field] <= 1000):
                    raise ToolError(f"Line {idx}: {field} must be between 0 and 1000")
        # For change, at least one field to change
        if action == "change":
            change_fields = {
                "quantity",
                "bundle_units",
                "sell_percent",
                "buy_percent",
            } & set(line.keys())
            if not change_fields:
                raise ToolError(f"Line {idx}: 'change' requires at least one field to change")

    # Verify shop exists and belongs to club
    shop = Shop.objects.for_club(ctx.club).filter(pk=shop_id).first()
    if not shop:
        raise ToolError(f"No shop with id {shop_id} in this club.")

    raw = {"shop_id": shop_id}
    if lines:
        raw["lines"] = lines
    if buy_mode is not None:
        raw["buy_mode"] = buy_mode
    if buy_list is not None:
        raw["buy_list"] = buy_list
    if enchantment_lines is not None:
        raw["enchantment_lines"] = enchantment_lines

    return submit_proposal(
        ctx,
        mcp_ctx,
        "shop_stock_update",
        "shop stock",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
