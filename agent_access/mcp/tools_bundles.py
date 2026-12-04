"""Agent tools: propose bundles of items, shops, stock and one action approved in one step.

A bundle is a single proposal whose children (items, shops, stock and at most one
downtime action) are approved, rejected or undone together. Nothing changes until
a club admin approves it.
"""

from typing import Any

from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.bundle import TEMP_ID_RE
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.mcp.limits import MAX_BUNDLE_CHILDREN, MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.models import ProposedChange
from agent_access.services.pending import PendingCapExceeded

from .server import ToolError, agent_tool


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a bundle, or empty string if not found."""
    try:
        path = reverse(
            "agent_access:bundle_detail", kwargs={"club_slug": club.slug, "pk": change.pk}
        )
    except NoReverseMatch:
        return ""
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


def _serialize_children(change: ProposedChange) -> list[dict[str, Any]]:
    children = []
    for child in change.children.order_by("id"):
        children.append(
            {
                "temp_id": child.temp_id,
                "kind": child.kind,
                "proposed_change_id": child.pk,
                "status": child.status,
            }
        )
    return children


@agent_tool
def propose_bundle(
    ctx,
    mcp_ctx: Context,
    items: list[dict] | None = None,
    shops: list[dict] | None = None,
    stock: list[dict] | None = None,
    action: dict | None = None,
    name: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a bundle: items, shops, stock and one downtime action approved in one step.

    Each item takes the ``propose_item`` fields plus a required ``temp_id``
    (for example ``$rope``). Each shop takes the ``propose_shop`` fields plus a
    required ``temp_id`` (for example ``$shop1``). Each stock entry takes:
    - ``shop_ref`` (temp id of a shop in this bundle) or ``shop_id`` (existing shop id)
    - ``lines``: list of stock lines, each with ``item_ref`` (temp id of an item
      in this bundle) or ``item_id`` (catalogue item id), plus optional
      ``bundle_units``, ``quantity``, ``sell_percent``, ``buy_percent``
    - optional ``temp_id`` (default ``$stock1``, ``$stock2``...)

    The action takes the ``propose_downtime_action`` fields plus an optional
    ``temp_id`` (default ``$action``).

    Children are created in order: items first, then shops, then stock, then the
    action. An action's reward items and a container's slot options can reference
    earlier items via ``item_ref: "$temp_id"`` in place of ``item_id`` (for
    example ``entries[*].items[*].item_ref`` or ``slots[*].options[*].item_ref``).
    Stock lines reference their items via ``item_ref`` and their shop via
    ``shop_ref`` (or ``shop_id`` for an existing shop).

    Limits: 1 to 25 children total, note at most 2000 characters,
    idempotency_key at most 200 characters, at most 20 pending bundles per
    connection.
    """
    children_raw: list[dict] = []

    if items is not None:
        if not isinstance(items, list):
            raise ToolError("items must be a list.")
        for index, item in enumerate(items):
            where = f"items[{index}]"
            if not isinstance(item, dict):
                raise ToolError(f"{where} must be an object.")
            payload = dict(item)
            temp_id = payload.pop("temp_id", None)
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ToolError(f"{where}: temp_id is required (for example $rope).")
            children_raw.append({"temp_id": temp_id, "kind": "item_create", "payload": payload})

    if shops is not None:
        if not isinstance(shops, list):
            raise ToolError("shops must be a list.")
        for index, shop in enumerate(shops):
            where = f"shops[{index}]"
            if not isinstance(shop, dict):
                raise ToolError(f"{where} must be an object.")
            payload = dict(shop)
            temp_id = payload.pop("temp_id", None)
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ToolError(f"{where}: temp_id is required (for example $shop1).")
            children_raw.append({"temp_id": temp_id, "kind": "shop_create", "payload": payload})

    if stock is not None:
        if not isinstance(stock, list):
            raise ToolError("stock must be a list.")
        for index, stock_entry in enumerate(stock):
            where = f"stock[{index}]"
            if not isinstance(stock_entry, dict):
                raise ToolError(f"{where} must be an object.")
            payload = dict(stock_entry)
            temp_id = payload.pop("temp_id", f"$stock{index + 1}")
            if not isinstance(temp_id, str) or not TEMP_ID_RE.match(temp_id):
                raise ToolError(f"{where}: temp_id must match ^$[a-z][a-z0-9_]{{0,38}}$.")
            # Validate stock entry structure
            if "shop_ref" not in payload and "shop_id" not in payload:
                raise ToolError(f"{where}: stock entry requires shop_ref or shop_id.")
            if (
                "lines" not in payload
                or not isinstance(payload["lines"], list)
                or not payload["lines"]
            ):
                raise ToolError(f"{where}: stock entry requires a non-empty lines list.")
            for line_idx, line in enumerate(payload["lines"]):
                if not isinstance(line, dict):
                    raise ToolError(f"{where}: lines[{line_idx}] must be an object.")
                if "item_ref" not in line and "item_id" not in line:
                    raise ToolError(f"{where}: lines[{line_idx}] requires item_ref or item_id.")
                if "action" in line and line["action"] != "add":
                    raise ToolError(
                        f"{where}: lines[{line_idx}]: bundle stock lines can only add. "
                        f"Use propose_shop_stock to change or remove stock."
                    )
            children_raw.append(
                {"temp_id": temp_id, "kind": "shop_stock_update", "payload": payload}
            )

    if action is not None:
        if not isinstance(action, dict):
            raise ToolError("action must be an object.")
        payload = dict(action)
        temp_id = payload.pop("temp_id", "$action")
        children_raw.append(
            {"temp_id": temp_id, "kind": "downtime_action_create", "payload": payload}
        )

    if not children_raw:
        raise ToolError(
            "A bundle needs 1 or more children: provide items, shops, stock and/or an action."
        )
    if len(children_raw) > MAX_BUNDLE_CHILDREN:
        raise ToolError(f"A bundle has at most {MAX_BUNDLE_CHILDREN} children.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    connection = ctx.connection

    try:
        change, created = propose_bundle_svc(
            connection,
            children_raw,
            name=name,
            note=note,
            idempotency_key=idempotency_key,
        )
    except PendingCapExceeded as exc:
        raise ToolError(exc.message) from exc
    except ChangeInvalid as exc:
        errors = getattr(exc, "errors", {})
        if errors:
            msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
            raise ToolError(f"{exc}: {msg}") from exc
        raise ToolError(str(exc)) from exc

    return _serialize(change, mcp_ctx, created=created)


def _serialize(change: ProposedChange, mcp_ctx: Context, created: bool) -> dict[str, Any]:
    return {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "status": change.status,
        "created": created,
        "review_url": _review_url(mcp_ctx, change.club, change),
        "children": _serialize_children(change),
    }
