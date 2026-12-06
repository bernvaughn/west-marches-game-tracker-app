"""Agent tools: read shops and propose a new shop.

A proposal never creates a Shop. A club admin must approve it first.
"""

from typing import Any

from django.db import transaction
from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.change_kinds import ChangeInvalid
from agent_access.mcp.limits import (
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
    MAX_PENDING_PER_CONNECTION,
    MAX_STOCK_LINES,
    MAX_TEXT,
)
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from agent_access.services.pending import (
    PendingCapExceeded,
    check_pending_cap,
    find_by_idempotency_key,
)
from shops.models import Shop

from .server import ToolError, agent_tool


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a proposed change, or empty string if not found.

    The URL name 'agent_access:change_detail' is added by T3 and does not exist yet.
    Catch NoReverseMatch and return "" so T2 works before T3 lands.
    """
    try:
        path = reverse(
            "agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk}
        )
    except NoReverseMatch:
        return ""
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


def _serialize_change(change: ProposedChange, mcp_ctx: Context) -> dict[str, Any]:
    """Serialize a ProposedChange for MCP responses."""
    return {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "status": change.status,
        "payload": change.payload,
        "review_url": _review_url(mcp_ctx, change.club, change),
    }


@agent_tool(read_only=True)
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
                "color": s.color,
                "silhouette": s.silhouette,
                "building": s.building,
                "street_position": s.street_position,
                "symbol": s.symbol,
            }
            for s in shops
        ]
    }


@agent_tool(read_only=True)
def get_shop(ctx, shop_id: int) -> dict[str, Any]:
    """Get a single shop by id, including its stock. Returns only shops in this club.

    Each stock row includes `stock_id` (the ShopStock primary key), which is
    required for the `propose_shop_stock` tool's change and remove actions.
    """
    shop = Shop.objects.for_club(ctx.club).filter(pk=shop_id).first()
    if not shop:
        raise ToolError(f"No shop with id {shop_id} in this club.")
    stock_rows = shop.stock.select_related("item").order_by("item__name", "bundle_units")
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


@agent_tool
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

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        # 2. Pending-name check (case-insensitive)
        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection, kind="shop_create", status=ProposedChange.Status.PENDING
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        # 3. Limit: at most MAX_PENDING_PER_CONNECTION pending shop_create proposals
        try:
            check_pending_cap(connection, "shop_create", "shop", MAX_PENDING_PER_CONNECTION)
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        # 4. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                "shop_create",
                raw,
                note=note,
                idempotency_key=idempotency_key,
            )
        except ChangeInvalid as exc:
            errors = getattr(exc, "errors", {})
            if errors:
                msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
                raise ToolError(f"{exc}: {msg}") from exc
            raise ToolError(str(exc)) from exc

    return _serialize_change(change, mcp_ctx) | {"created": created}


@agent_tool
def propose_shop_stock(
    ctx,
    mcp_ctx: Context,
    shop_id: int,
    lines: list[dict[str, Any]],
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
    if not isinstance(lines, list) or not lines:
        raise ToolError("lines must be a non-empty list.")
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
            if "item_id" not in line:
                raise ToolError(f"Line {idx}: 'add' requires item_id")
            if not isinstance(line["item_id"], int):
                raise ToolError(f"Line {idx}: item_id must be an integer")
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

    raw = {"shop_id": shop_id, "lines": lines}
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        # 2. Limit: at most MAX_PENDING_PER_CONNECTION pending shop_stock_update proposals
        try:
            check_pending_cap(
                connection,
                "shop_stock_update",
                "shop stock",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        # 3. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                "shop_stock_update",
                raw,
                note=note,
                idempotency_key=idempotency_key,
            )
        except ChangeInvalid as exc:
            errors = getattr(exc, "errors", {})
            if errors:
                msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
                raise ToolError(f"{exc}: {msg}") from exc
            raise ToolError(str(exc)) from exc

    return _serialize_change(change, mcp_ctx) | {"created": created}
