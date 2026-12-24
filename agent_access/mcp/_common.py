"""Shared helpers for MCP tools.

Consolidates the proposal flow, URL helpers and change serialization.
"""

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from accounts.plan_limits import can_add
from agent_access.change_kinds import ChangeInvalid
from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
    MAX_PENDING_PER_CONNECTION,
)
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from agent_access.services.pending import (
    PendingCapExceeded,
    check_pending_cap,
    find_by_idempotency_key,
)
from agent_access.services.plan_room import CREATE_RESOURCE
from ledger.coins import format_coins


def absolute_url(mcp_ctx: Context, route: str, club, pk: int) -> str:
    """Return the absolute URL for a route, or empty string if not found.

    Tries to prefix with `request.base_url` when present; otherwise returns
    the path. Catches only `NoReverseMatch`.
    """
    try:
        path = reverse(route, kwargs={"club_slug": club.slug, "pk": pk})
    except NoReverseMatch:
        return ""
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


def with_coins_formatted(payload: Any) -> Any:
    """Return a copy of `payload` with `coins_formatted` added to each entry.

    Never mutates the input. Only entries that are dicts with an int `coins`
    get the new key; everything else is copied as-is.
    """
    if not isinstance(payload, dict):
        return payload
    result = {}
    for key, value in payload.items():
        if key == "entries" and isinstance(value, list):
            result[key] = [
                {**entry, "coins_formatted": format_coins(entry["coins"])}
                if isinstance(entry, dict)
                and isinstance(entry.get("coins"), int)
                and not isinstance(entry.get("coins"), bool)
                else entry
                for entry in value
            ]
        else:
            result[key] = value
    return result


def serialize_change(
    change: ProposedChange,
    mcp_ctx: Context,
    *,
    before_applied: bool = False,
    note_created: bool = False,
    format_coins_flag: bool = False,
) -> dict[str, Any]:
    """Serialize a ProposedChange for MCP responses.

    Args:
        change: The ProposedChange to serialize.
        mcp_ctx: The MCP context for URL building.
        before_applied: Include `before` and `applied` fields (downtime, quests).
        note_created: Include `note` and `created` timestamp (rotations, features, items).
        format_coins_flag: Wrap payload/before/applied with `with_coins_formatted`
            (downtime, quests, changes list).
    """
    fmt = with_coins_formatted if format_coins_flag else lambda x: x

    payload = change.payload
    if change.kind == "bundle":
        # The parent payload only keeps `name` in sync after an update; read
        # the children from the child rows so the read-back is current.
        payload = bundle_read_back(change)

    base = {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "status": change.status,
        "payload": fmt(payload),
        "review_url": absolute_url(mcp_ctx, "agent_access:change_detail", change.club, change.pk),
        "next_step": (
            "A club admin must approve this."
            if change.status == ProposedChange.Status.PENDING
            else None
        ),
    }

    if before_applied:
        from agent_access.change_kinds.downtime_action import project_snapshot_for

        base["before"] = fmt(project_snapshot_for(change, change.before))
        base["applied"] = fmt(project_snapshot_for(change, change.applied))

    if note_created:
        base["note"] = change.note
        base["created"] = change.created.isoformat() if change.created else None

    return base


def bundle_read_back(change: ProposedChange) -> dict[str, Any]:
    """Build a bundle MCP payload from its child rows.

    The parent row only keeps ``name`` in sync after ``update_pending_proposal``;
    the child payloads live on the child rows. Reading from the rows keeps
    ``payload`` and ``effective_payload`` current for `update_pending_proposal`
    and `list_proposed_changes`. An approved or rejected child reads back as
    stored. With no child rows, falls back to the parent payload.
    """
    children = list(change.children.all())
    if not children:
        return change.payload or {}
    children.sort(key=lambda child: child.pk)
    return {
        "name": (change.payload or {}).get("name", ""),
        "children": [
            {
                "temp_id": child.temp_id,
                "kind": child.kind,
                "payload": child.payload or {},
                "before": child.before or {},
            }
            for child in children
        ],
    }


def decided_at(change: ProposedChange) -> str | None:
    """Return the decision timestamp for a change.

    Priority: approved_at, then rejected_at, then reversed_at.
    """
    if change.approved_at:
        return change.approved_at.isoformat()
    if change.rejected_at:
        return change.rejected_at.isoformat()
    if change.reversed_at:
        return change.reversed_at.isoformat()
    return None


def change_invalid_to_tool_error(exc: ChangeInvalid):
    """Convert a ChangeInvalid exception to a ToolError with formatted message."""
    from .server import ToolError

    errors = getattr(exc, "errors", {})
    if errors:
        msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
        raise ToolError(f"{exc}: {msg}") from exc
    raise ToolError(str(exc)) from exc


def submit_proposal(
    ctx,
    mcp_ctx: Context,
    kind: str,
    label: str,
    raw: dict[str, Any],
    note: str,
    idempotency_key: str,
    serialize: Callable[[ProposedChange, Context], dict[str, Any]],
    *,
    dedupe: tuple[str, Any] | None = None,
    on_created: Callable[[ProposedChange], None] | None = None,
) -> dict[str, Any]:
    """Shared proposal flow used by all `propose_*` tools.

    Performs inside `transaction.atomic()`:
    1. Idempotency key lookup
    2. Pending-name/field dedupe scan (if `dedupe=(field, value)`)
    3. Pending cap check
    4. `changes_service.propose`
    5. `ChangeInvalid` to `ToolError`

    Returns `serialize(change, mcp_ctx) | {"created": bool}`.

    After the atomic block, calls `on_created(change)` when created
    (used by feature_request for audit write).

    The `dedupe` parameter replaces the old `dedupe_name`: use
    `dedupe=("name", name)` for casefold name dedupe, `dedupe=("text", text)`
    for feature_request, `dedupe=("rotation_id", rotation_id)` for int compare,
    or `None` for no dedupe (e.g., shop_stock_update).
    """
    from .server import ToolError

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return serialize(existing, mcp_ctx) | {"created": False}

        # 2. Pending dedupe (field, value) scan
        if dedupe is not None:
            field, value = dedupe
            pending_changes = ProposedChange.objects.for_club(club).filter(
                connection=connection,
                kind=kind,
                status=ProposedChange.Status.PENDING,
            )
            for pending in pending_changes:
                payload_value = pending.payload.get(field)
                if isinstance(payload_value, str) and isinstance(value, str):
                    if payload_value.strip().casefold() == value.strip().casefold():
                        return serialize(pending, mcp_ctx) | {"created": False}
                elif payload_value == value:
                    return serialize(pending, mcp_ctx) | {"created": False}

        # 2b. A create proposal needs room on the plan.
        resource = CREATE_RESOURCE.get(kind)
        if resource is not None:
            room = can_add(club, resource)
            if not room.ok:
                raise ToolError(room.message)

        # 3. Pending cap check
        try:
            check_pending_cap(connection, kind, label, MAX_PENDING_PER_CONNECTION)
        except PendingCapExceeded as exc:
            from agent_access.change_kinds.bundle import CHILD_KINDS

            message = exc.message
            if kind in CHILD_KINDS:
                message += " To send many changes, use propose_bundle: it counts as one proposal."
            raise ToolError(message) from exc

        # 4. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                kind,
                raw,
                note=note,
                idempotency_key=idempotency_key,
            )
        except ChangeInvalid as exc:
            raise change_invalid_to_tool_error(exc) from exc

    # 5. Post-commit callback (feature_request audit)
    if created and on_created is not None:
        on_created(change)

    return serialize(change, mcp_ctx) | {"created": created}


def check_text_args(
    *,
    name: str | None = None,
    description: str | None = None,
    note: str | None = "",
    idempotency_key: str | None = "",
    name_required: bool = True,
) -> str | None:
    """Check the shared text arguments of a propose tool and return the stripped name.

    Order: name, description, note, idempotency key. With `name_required=False`
    and `name=None` the name checks are skipped and `None` is returned.
    """
    from .server import ToolError

    if name_required or name is not None:
        name = (name or "").strip()
        if name_required and not name:
            raise ToolError("name is required.")
        if len(name) > MAX_NAME:
            raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(description or "") > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")
    return name


def to_whole_number(value: Any, field: str) -> int | None:
    """Return `None` for `None`, else `int(value)`, else raise a ToolError."""
    from .server import ToolError

    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as err:
        raise ToolError(f"{field} must be a whole number.") from err
