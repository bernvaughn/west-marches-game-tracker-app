"""Agent tools: read rotations and propose create/update/retire rotations.

A proposal never changes a Rotation. A club admin must approve it first.
"""

from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from mcp.server.mcpserver import Context

from agent_access.change_kinds import ChangeInvalid
from agent_access.mcp.limits import (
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
from shops.models import Rotation
from shops.services._core import open_shops

from .server import ToolError, agent_tool


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a proposed change, or empty string if not found."""
    from django.urls import NoReverseMatch, reverse

    try:
        path = reverse(
            "agent_access:change_detail",
            kwargs={"club_slug": club.slug, "pk": change.pk},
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
        "before": change.before,
        "applied": change.applied,
        "note": change.note,
        "review_url": _review_url(mcp_ctx, change.club, change),
        "created": change.created.isoformat() if change.created else None,
    }


@agent_tool(read_only=True)
def list_rotations(ctx, only_current: bool = False) -> dict[str, Any]:
    """List all rotations in this club, with their shops and which shops are open today.

    Read only. Club scoped. Nothing a proposal does shows here until an admin
    approves it.

    Rotation names are not unique; use `rotation_id` (from this list) to name a
    rotation in propose_rotation_update or propose_rotation_retire.

    `only_current`: when true, only rotations open today are returned.

    Each row: rotation_id, name, start_date, end_date (null = never closes),
    shops [{shop_id, name}], open_today_shops [{shop_id, name}].
    Open-today = rotation shops that are open today (matches the street).

    Rows are ordered by start date descending, then id.
    """
    today = timezone.localdate()
    open_today_ids = set(open_shops(ctx.club, today).values_list("id", flat=True))

    qs = Rotation.objects.for_club(ctx.club).prefetch_related("shops").order_by("-open_date", "id")
    if only_current:
        qs = qs.filter(
            Q(open_date__lte=today) & (Q(close_date__isnull=True) | Q(close_date__gte=today))
        )

    rows = []
    for rotation in qs:
        shops = [
            {"shop_id": shop.id, "name": shop.name} for shop in rotation.shops.all().order_by("id")
        ]
        open_today_shops = [s for s in shops if s["shop_id"] in open_today_ids]
        rows.append(
            {
                "rotation_id": rotation.id,
                "name": rotation.name,
                "start_date": rotation.open_date.isoformat(),
                "end_date": (rotation.close_date.isoformat() if rotation.close_date else None),
                "shops": shops,
                "open_today_shops": open_today_shops,
            }
        )

    return {"rotations": rows, "only_current": bool(only_current)}


@agent_tool
def propose_rotation(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    start_date: str | None = None,
    shops: list[dict] | None = None,
    end_date: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new rotation. It does not exist until a club admin approves it.

    Never creates a rotation; a club admin must approve it first.

    Rotation names are not unique. Use `list_rotations` to read rotations and
    name a rotation by `rotation_id` when updating or retiring it.

    `shops` is a list of {"shop_id": n} (a bare int is accepted too). At least
    one shop is required. The list replaces any previous list on update.

    `start_date` and `end_date` are ISO dates (YYYY-MM-DD). Past dates are
    allowed. `end_date` may be omitted: the rotation never closes. `end_date`
    must not be before `start_date`.

    Nothing changes until a club admin approves it. At most 20 pending
    rotation_create proposals per connection.

    Limits: name 200 chars, note 2000 chars, idempotency_key 200 chars.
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
    if shops is None:
        shops = []

    raw = {"name": name}
    if start_date is not None:
        raw["start_date"] = start_date
    if end_date is not None:
        raw["end_date"] = end_date
    raw["shops"] = shops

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
            kind="rotation_create",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        # 3. Limit: at most MAX_PENDING_PER_CONNECTION pending rotation_create proposals
        try:
            check_pending_cap(
                connection,
                "rotation_create",
                "rotation",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        # 4. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                "rotation_create",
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
def propose_rotation_update(
    ctx,
    mcp_ctx: Context,
    rotation_id: int | None = None,
    name: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    shops: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Change named fields of one rotation.

    Identifies the rotation by `rotation_id` (rotation names are not unique).
    At least one of name, start_date, end_date or shops must be provided.
    Nothing changes until a club admin approves it.

    `shops` replaces the full shop list. `start_date` cannot be cleared.
    `end_date: ""` clears the end date (the rotation never closes); it never
    closes the rotation by setting a date in the past.

    Refused if the rotation changed since the proposal (stale) at approval
    time.

    `start_date` and `end_date` are ISO dates (YYYY-MM-DD). Past dates are
    allowed. `end_date` must not be before `start_date`.

    At most 20 pending rotation_update proposals per connection.

    Limits: name 200 chars, note 2000 chars, idempotency_key 200 chars.
    """
    if rotation_id is None:
        raise ToolError("rotation_id is required.")
    if isinstance(rotation_id, bool) or not isinstance(rotation_id, int):
        raise ToolError("rotation_id must be a whole number.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    if name is not None and len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")

    raw = {"rotation_id": rotation_id}
    if name is not None:
        raw["name"] = name
    if start_date is not None:
        raw["start_date"] = start_date
    if end_date is not None:
        raw["end_date"] = end_date
    if shops is not None:
        raw["shops"] = shops

    if len(raw) == 1:
        raise ToolError("At least one of name, start_date, end_date or shops must be provided.")

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="rotation_update",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("rotation_id") == rotation_id:
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "rotation_update",
                "rotation update",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "rotation_update",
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
def propose_rotation_retire(
    ctx,
    mcp_ctx: Context,
    rotation_id: int | None = None,
    end_date: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Retire a rotation by setting its end date (defaults to today).

    Never deletes a rotation. Nothing changes until a club admin approves it.

    Identifies the rotation by `rotation_id` (rotation names are not unique).
    Refused if the rotation's end date changed since the proposal (stale) at
    approval time.

    `end_date` is an ISO date (YYYY-MM-DD). It must not be before the
    rotation's start date.

    At most 20 pending rotation_retire proposals per connection.

    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    if rotation_id is None:
        raise ToolError("rotation_id is required.")
    if isinstance(rotation_id, bool) or not isinstance(rotation_id, int):
        raise ToolError("rotation_id must be a whole number.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"rotation_id": rotation_id}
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
            kind="rotation_retire",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("rotation_id") == rotation_id:
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "rotation_retire",
                "rotation retire",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "rotation_retire",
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
