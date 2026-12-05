"""Agent tools: read downtime actions and propose create/update/retire.

A proposal never changes a DowntimeAction. A club admin must approve it first.
"""

from typing import Any

from django.db import transaction
from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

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
from downtime.models import DowntimeAction
from ledger.coins import format_coins

from .server import ToolError, agent_tool


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a proposed change, or empty string if not found."""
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


def _with_coins_formatted(payload: Any) -> Any:
    """Return a copy of `payload` with `coins_formatted` added to each reward entry.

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


def _serialize_change(change: ProposedChange, mcp_ctx: Context) -> dict[str, Any]:
    """Serialize a ProposedChange for MCP responses."""
    return {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "status": change.status,
        "payload": _with_coins_formatted(change.payload),
        "before": _with_coins_formatted(change.before),
        "applied": _with_coins_formatted(change.applied),
        "review_url": _review_url(mcp_ctx, change.club, change),
    }


@agent_tool(read_only=True)
def list_downtime_actions(ctx) -> dict[str, Any]:
    """List all downtime actions in this club, with their current status (live, upcoming, ended).

    Read only. Club scoped.
    """
    from django.utils import timezone

    actions = DowntimeAction.objects.for_club(ctx.club).order_by("name", "id")
    today = timezone.localdate()
    return {
        "actions": [
            {
                "action_id": a.pk,
                "name": a.name,
                "description": a.description,
                "cost": a.cost,
                "start_date": a.start_date.isoformat() if a.start_date else None,
                "end_date": a.end_date.isoformat() if a.end_date else None,
                "status": a.status_on(today),
            }
            for a in actions
        ]
    }


@agent_tool(read_only=True)
def get_downtime_action(ctx, action_id: int) -> dict[str, Any]:
    """Get a single downtime action by id with its reward entries and chances. Club scoped only."""
    from agent_access.mcp.tools_lookup import action_detail

    return action_detail(ctx, action_id)


@agent_tool
def propose_downtime_action(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str = "",
    cost: int | None = 1,
    start_date: str | None = None,
    end_date: str | None = None,
    entries: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new downtime action. It is not usable until a club admin approves it.

    Never creates an action; a club admin must approve it first.

    Refused if an active action in this club already has this name (case-insensitive).
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    `entries` is the reward table, defaulting to an empty table. Each entry is:
    {"label", "weight" (>= 1, relative chance), "coins" (>= 0, copper),
    "items": [{"item_id", "quantity" (>= 1)}]}.
    At most 25 entries and 20 items per entry. An entry with no coins and no
    items is allowed (it pays nothing). Unknown item ids are refused.
    Weight is a relative chance, not a percent.

    Limits: name 200 chars, description 5000 chars, note 2000 chars.
    At most 20 pending downtime action proposals per connection.

    Units: cost is in downtime points. Entry weight is a relative chance.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(description or "") > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    if cost is not None:
        try:
            cost = int(cost)
        except (TypeError, ValueError) as err:
            raise ToolError("cost must be a whole number.") from err

    raw = {"name": name}
    if description:
        raw["description"] = description
    if cost is not None:
        raw["cost"] = cost
    if start_date:
        raw["start_date"] = start_date
    if end_date:
        raw["end_date"] = end_date
    if entries is not None:
        raw["entries"] = entries

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        # 2. Pending-name check (case-insensitive)
        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="downtime_action_create",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        # 3. Limit: at most MAX_PENDING_PER_CONNECTION pending downtime_action_create proposals
        try:
            check_pending_cap(
                connection,
                "downtime_action_create",
                "downtime action",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        # 4. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                "downtime_action_create",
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
def propose_downtime_action_update(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str | None = None,
    cost: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    entries: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Change named fields of one downtime action.

    Identifies the action by name (case-insensitive). At least one of
    description, cost, start_date, end_date or entries must be provided.
    Nothing changes until a club admin approves it.

    `entries` replaces the whole reward table when provided; omit it to leave
    the table unchanged, or pass [] to clear it. Each entry is:
    {"label", "weight" (>= 1, relative chance), "coins" (>= 0, copper),
    "items": [{"item_id", "quantity" (>= 1)}]}.
    At most 25 entries and 20 items per entry. Unknown item ids are refused.
    Weight is a relative chance, not a percent.

    Refused if the action changed since the proposal (stale) at approval time.

    Limits: name 200 chars, description 5000 chars, note 2000 chars.
    At most 20 pending downtime_action_update proposals per connection.

    Units: cost is in downtime points. Entry weight is a relative chance.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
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
    if description is not None and len(description) > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if cost is not None:
        try:
            cost = int(cost)
        except (TypeError, ValueError) as err:
            raise ToolError("cost must be a whole number.") from err

    raw = {"name": name}
    if description is not None:
        raw["description"] = description
    if cost is not None:
        raw["cost"] = cost
    if start_date is not None:
        raw["start_date"] = start_date
    if end_date is not None:
        raw["end_date"] = end_date
    if entries is not None:
        raw["entries"] = entries

    if len(raw) == 1:
        raise ToolError(
            "At least one of description, cost, start_date, end_date or entries must be provided."
        )

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="downtime_action_update",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "downtime_action_update",
                "downtime action update",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "downtime_action_update",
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
def propose_downtime_action_retire(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    end_date: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Retire a downtime action by setting its end date (defaults to today).

    Never deletes an action. Nothing changes until a club admin approves it.

    Identifies the action by name (case-insensitive). Refused if the action's
    end date changed since the proposal (stale) at approval time.

    Limits: name 200 chars, note 2000 chars.
    At most 20 pending downtime_action_retire proposals per connection.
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
    if end_date is not None:
        raw["end_date"] = end_date

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="downtime_action_retire",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "downtime_action_retire",
                "downtime action retire",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "downtime_action_retire",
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
