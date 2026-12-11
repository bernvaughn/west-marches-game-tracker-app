"""Agent tools: propose new catalogue items.

A proposal never creates an items.Item. A game master or club admin must approve it first.
"""

from typing import Annotated, Any

from django.db import transaction
from django.urls import reverse
from mcp.server.mcpserver import Context
from pydantic import BeforeValidator

from agent_access.change_kinds import ChangeInvalid
from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
    MAX_PENDING_PER_CONNECTION,
)
from agent_access.models import ProposedChange, ProposedItem
from agent_access.services import changes as changes_service
from agent_access.services.pending import (
    PendingCapExceeded,
    check_pending_cap,
    find_by_idempotency_key,
)
from agent_access.similar_names import find_similar_item_names, format_similar_warning
from items.models import Item
from ledger.coins import format_coins

from .server import ToolError, agent_tool


def _reject_bool(v):
    """Pydantic validator to reject bool while accepting int/str."""
    if isinstance(v, bool):
        raise ValueError("must be a whole number of copper pieces, not a boolean")
    return v


CoinValue = Annotated[int | str | None, BeforeValidator(_reject_bool)]


def _review_url(mcp_ctx, club, proposal):
    path = reverse(
        "agent_access:proposed_item_detail", kwargs={"club_slug": club.slug, "pk": proposal.pk}
    )
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


def _serialize(p, mcp_ctx):
    return {
        "proposed_item_id": p.pk,
        "name": p.name,
        "description": p.description,
        "traits": p.traits,
        "details": p.details,
        "gm_details": p.gm_details,
        "value_cp": p.value_cp,
        "value": format_coins(p.value_cp) if p.value_cp else "",
        "status": p.status,
        "approved_item_id": p.approved_item_id,
        "review_url": _review_url(mcp_ctx, p.club, p),
    }


def _review_url_change(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a proposed change, or empty string if not found."""
    try:
        path = reverse(
            "agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk}
        )
    except Exception:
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
        "before": change.before,
        "applied": change.applied,
        "note": change.note,
        "review_url": _review_url_change(mcp_ctx, change.club, change),
        "created": change.created.isoformat() if change.created else None,
        "decided": (
            change.approved_at.isoformat()
            if change.approved_at
            else change.rejected_at.isoformat()
            if change.rejected_at
            else change.reversed_at.isoformat()
            if change.reversed_at
            else None
        ),
    }


@agent_tool
def propose_item(
    ctx,
    mcp_ctx: Context,
    name: str,
    description: str = "",
    traits: str = "",
    details: str = "",
    gm_details: str = "",
    symbol: str = "",
    rarity: str = "",
    magic_type: str = "",
    value_cp: int = 0,
    weight_lb: str | None = None,
    is_container: bool = False,
    is_stacked: bool = False,
    no_starting_equipment: bool = False,
    unit_name: str = "",
    value_units: int = 1,
    slots: list | None = None,
    coins_min_cp: CoinValue = None,
    coins_max_cp: CoinValue = None,
    coins_round_cp: CoinValue = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new catalogue item. It is not usable until a game master approves it.

    Accepts every stored item field plus `slots` for containers.
    Refused if an active item already has this name.
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    A similar name only warns: it does not block proposing.

    Limits: name 200 chars, text fields 5000 chars, symbol 8 chars, unit_name 40 chars,
    value_cp 0..2147483647, weight_lb up to 2 decimals (in pounds), value_units >= 1.
    At most 20 pending item_create proposals per connection.

    Units: weight_lb is in pounds (e.g., 1.25), value_cp is in copper pieces.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    Coin amounts are in copper: 5 gp = 500 cp, 1 pp = 1,000 cp.
    `no_starting_equipment` true means players cannot pick the item as a magic starting item.
    Pass coins_min_cp, coins_max_cp, coins_round_cp (all in copper) for a coin
    range on a container. Send blank to clear.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    for label, text in (
        ("description", description),
        ("traits", traits),
        ("details", details),
        ("gm_details", gm_details),
    ):
        if len(text or "") > MAX_DESCRIPTION:
            raise ToolError(f"{label} must be at most {MAX_DESCRIPTION} characters.")
    if isinstance(value_cp, bool) or not isinstance(value_cp, int) or value_cp < 0:
        raise ToolError("value_cp must be a whole number of copper pieces, 0 or more.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if description:
        raw["description"] = description
    if traits:
        raw["traits"] = traits
    if details:
        raw["details"] = details
    if gm_details:
        raw["gm_details"] = gm_details
    if symbol:
        raw["symbol"] = symbol
    if rarity:
        raw["rarity"] = rarity
    if magic_type:
        raw["magic_type"] = magic_type
    if value_cp != 0:
        raw["value_cp"] = value_cp
    if weight_lb is not None:
        raw["weight_lb"] = weight_lb
    if is_container:
        raw["is_container"] = True
    if is_stacked:
        raw["is_stacked"] = True
    if no_starting_equipment:
        raw["no_starting_equipment"] = True
    if unit_name:
        raw["unit_name"] = unit_name
    if value_units != 1:
        raw["value_units"] = value_units
    if slots is not None:
        raw["slots"] = slots
    if coins_min_cp is not None:
        raw["coins_min_cp"] = coins_min_cp
    if coins_max_cp is not None:
        raw["coins_max_cp"] = coins_max_cp
    if coins_round_cp is not None:
        raw["coins_round_cp"] = coins_round_cp

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {
                "created": False,
                "warnings": [],
                "similar_items": [],
            }

        # 2. Pending-name check (case-insensitive)
        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="item_create",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {
                    "created": False,
                    "warnings": [],
                    "similar_items": [],
                }

        # 3. Limit: at most MAX_PENDING_PER_CONNECTION pending item_create proposals
        try:
            check_pending_cap(
                connection,
                "item_create",
                "item",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        # 4. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                "item_create",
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

    # Similar item names warning (never blocks)
    matches = find_similar_item_names(club, name, exclude_change_ids=[change.pk])
    warnings = [format_similar_warning(matches)] if matches else []
    similar_items = matches if matches else []

    return _serialize_change(change, mcp_ctx) | {
        "created": created,
        "warnings": warnings,
        "similar_items": similar_items,
    }


@agent_tool
def propose_item_update(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str | None = None,
    traits: str | None = None,
    details: str | None = None,
    gm_details: str | None = None,
    symbol: str | None = None,
    rarity: str | None = None,
    magic_type: str | None = None,
    value_cp: int | None = None,
    weight_lb: str | None = None,
    is_container: bool | None = None,
    is_stacked: bool | None = None,
    no_starting_equipment: bool | None = None,
    unit_name: str | None = None,
    value_units: int | None = None,
    slots: list | None = None,
    coins_min_cp: CoinValue = None,
    coins_max_cp: CoinValue = None,
    coins_round_cp: CoinValue = None,
    new_name: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Change named fields of one catalogue item.

    Identifies the item by name (case-insensitive). At least one field must be
    provided. Use `new_name` to rename. `slots` replaces the whole loot table.
    Nothing changes until a club admin approves it.

    Refused if the item changed since the proposal (stale) at approval time.

    A similar name only warns: it does not block proposing.

    Limits: text fields 5000 chars, symbol 8 chars, unit_name 40 chars,
    value_cp 0..2147483647, weight_lb up to 2 decimals (in pounds), value_units >= 1.
    At most 20 pending item_update proposals per connection.

    Units: weight_lb is in pounds (e.g., 1.25), value_cp is in copper pieces.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    Coin amounts are in copper: 5 gp = 500 cp, 1 pp = 1,000 cp.
    `no_starting_equipment` true means players cannot pick the item as a magic starting item.
    Pass coins_min_cp, coins_max_cp, coins_round_cp (all in copper) to set a coin
    range on a container. Send blank ("") to clear all three. Unset (None) keeps
    the current value.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if description is not None:
        raw["description"] = description
    if traits is not None:
        raw["traits"] = traits
    if details is not None:
        raw["details"] = details
    if gm_details is not None:
        raw["gm_details"] = gm_details
    if symbol is not None:
        raw["symbol"] = symbol
    if rarity is not None:
        raw["rarity"] = rarity
    if magic_type is not None:
        raw["magic_type"] = magic_type
    if value_cp is not None:
        raw["value_cp"] = value_cp
    if weight_lb is not None:
        raw["weight_lb"] = weight_lb
    if is_container is not None:
        raw["is_container"] = is_container
    if is_stacked is not None:
        raw["is_stacked"] = is_stacked
    if no_starting_equipment is not None:
        raw["no_starting_equipment"] = no_starting_equipment
    if unit_name is not None:
        raw["unit_name"] = unit_name
    if value_units is not None:
        raw["value_units"] = value_units
    if slots is not None:
        raw["slots"] = slots
    if coins_min_cp is not None:
        raw["coins_min_cp"] = coins_min_cp
    if coins_max_cp is not None:
        raw["coins_max_cp"] = coins_max_cp
    if coins_round_cp is not None:
        raw["coins_round_cp"] = coins_round_cp
    if new_name is not None:
        raw["new_name"] = new_name

    if len(raw) == 1:
        raise ToolError("At least one field to change must be provided.")

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {
                "created": False,
                "warnings": [],
                "similar_items": [],
            }

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="item_update",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {
                    "created": False,
                    "warnings": [],
                    "similar_items": [],
                }

        try:
            check_pending_cap(
                connection,
                "item_update",
                "item update",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "item_update",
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

    # Similar item names warning (never blocks) — only when renaming
    new_name = raw.get("new_name")
    warnings = []
    similar_items = []
    if new_name:
        # Exclude the item being renamed (match by current name, case-insensitive, active)
        item_to_rename = (
            Item.objects.for_club(club).filter(name__iexact=name, retired=False).first()
        )
        exclude_item_pk = item_to_rename.pk if item_to_rename else None
        matches = find_similar_item_names(
            club, new_name, exclude_item_pk=exclude_item_pk, exclude_change_ids=[change.pk]
        )
        warnings = [format_similar_warning(matches)] if matches else []
        similar_items = matches if matches else []

    return _serialize_change(change, mcp_ctx) | {
        "created": created,
        "warnings": warnings,
        "similar_items": similar_items,
    }


@agent_tool
def propose_item_retire(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Retire a catalogue item by setting retired=True.

    Never deletes an item. Nothing changes until a club admin approves it.

    Identifies the item by name (case-insensitive). Refused if the item's
    retired status changed since the proposal (stale) at approval time.

    Limits: name 200 chars, note 2000 chars.
    At most 20 pending item_retire proposals per connection.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="item_retire",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "item_retire",
                "item retire",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "item_retire",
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


@agent_tool(read_only=True)
def list_proposed_items(ctx, mcp_ctx: Context, status: str = "pending") -> dict[str, Any]:
    """List item proposals for this club (legacy ProposedItem table).
    Status is pending, approved, rejected or all.

    Nothing here is usable until a game master approves it.
    Use list_proposed_changes for the new item_create, item_update,
    item_retire proposals.
    """
    from agent_access.mcp.limits import STATUSES

    if status != "all" and status not in STATUSES:
        raise ToolError("status must be pending, approved, rejected or all.")
    qs = ProposedItem.objects.for_club(ctx.club)
    if status != "all":
        qs = qs.filter(status=status)
    return {
        "status": status,
        "proposed_items": [_serialize(p, mcp_ctx) for p in qs.order_by("-created", "-pk")],
    }
