"""Agent tools: read shops and propose a new shop.

A proposal never creates a Shop. A club admin must approve it first.
"""

from typing import Any

from django.db import transaction
from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.change_kinds import ChangeInvalid
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from shops.models import Shop

from .server import ToolError, agent_tool

MAX_NAME = 200
MAX_TEXT = 5000
MAX_NOTE = 2000
MAX_PENDING_PER_CONNECTION = 20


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


@agent_tool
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


@agent_tool
def get_shop(ctx, shop_id: int) -> dict[str, Any]:
    """Get a single shop by id, including its stock. Returns only shops in this club."""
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
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new shop. It is not usable until a club admin approves it.

    Never creates a shop; a club admin must approve it first.

    Refused if an active shop in this club already has this name (case-insensitive).
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    Limits: name 200 chars, description/keeper text 5000 chars, note 2000 chars.
    At most 20 pending shop_create proposals per connection.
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
    if idempotency_key and len(idempotency_key) > 200:
        raise ToolError("idempotency_key must be at most 200 characters.")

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

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        if idempotency_key:
            existing = (
                ProposedChange.objects.for_club(club)
                .filter(connection=connection, idempotency_key=idempotency_key)
                .first()
            )
            if existing:
                return _serialize_change(existing, mcp_ctx) | {"created": False}

        # 2. Pending-name check (case-insensitive)
        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection, kind="shop_create", status=ProposedChange.Status.PENDING
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        # 3. Limit: at most 20 pending shop_create proposals for this connection
        pending_count = pending_changes.count()
        if pending_count >= MAX_PENDING_PER_CONNECTION:
            raise ToolError(
                f"At most {MAX_PENDING_PER_CONNECTION} pending shop proposals allowed "
                f"per connection."
            )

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
