"""Agent tools: read rotations and propose create/update/retire rotations.

A proposal never changes a Rotation. A club admin must approve it first.
"""

from functools import partial
from typing import Any

from django.db.models import Q
from django.utils import timezone
from mcp.server.mcpserver import Context

from agent_access.mcp.limits import (
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
)
from shops.models import Rotation
from shops.services._core import open_shops

from ._common import (
    serialize_change,
    submit_proposal,
)
from .server import ToolError, agent_tool

# Serializer: before_applied + note_created for before, applied, note, created timestamp
_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


@agent_tool(read_only=True, feature="shops")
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


@agent_tool(feature="shops")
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

    return submit_proposal(
        ctx,
        mcp_ctx,
        "rotation_create",
        "rotation",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


@agent_tool(feature="shops")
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

    return submit_proposal(
        ctx,
        mcp_ctx,
        "rotation_update",
        "rotation update",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("rotation_id", rotation_id),
    )


@agent_tool(feature="shops")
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

    return submit_proposal(
        ctx,
        mcp_ctx,
        "rotation_retire",
        "rotation retire",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("rotation_id", rotation_id),
    )
