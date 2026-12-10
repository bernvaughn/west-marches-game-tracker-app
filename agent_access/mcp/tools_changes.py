"""Agent tools: list proposed changes.

Agents can only look up and propose changes. Nothing changes until a club
admin approves it.
"""

from typing import Any

from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.change_kinds import all_kinds
from agent_access.mcp.limits import CHANGE_STATUSES, LIST_STATUS_ALL
from agent_access.models import ProposedChange

from .paging import paginate
from .server import ToolError, agent_tool
from .tools_downtime import _with_coins_formatted

VALID_STATUSES = set(CHANGE_STATUSES) | {LIST_STATUS_ALL}


def _valid_kinds() -> set[str]:
    """Return registered change kind keys (built lazily for dynamic registration)."""
    return {k.key for k in all_kinds()}


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a proposed change, or empty string if not found."""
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
    # effective_payload is edited_payload if present, otherwise payload
    effective_payload = (
        change.edited_payload if change.edited_payload is not None else change.payload
    )

    # target_type as "app.model" or None
    target_type = None
    if change.target_content_type_id:
        target_type = f"{change.target_content_type.app_label}.{change.target_content_type.model}"

    # created_id: target_id when kind ends in _create and status is
    # approved/reversed, else None
    created_id = None
    if change.kind.endswith("_create") and change.status in (
        ProposedChange.Status.APPROVED,
        ProposedChange.Status.REVERSED,
    ):
        created_id = change.target_id

    # children: only for rows that have any (use prefetched children to avoid N+1)
    children = None
    child_list = list(change.children.all())
    if child_list:
        child_list.sort(key=lambda c: c.id)
        children = [
            {
                "temp_id": child.temp_id,
                "kind": child.kind,
                "status": child.status,
                "created_id": child.target_id
                if child.kind.endswith("_create")
                and child.status
                in (
                    ProposedChange.Status.APPROVED,
                    ProposedChange.Status.REVERSED,
                )
                else None,
            }
            for child in child_list
        ]

    # decided timestamp
    decided = None
    if change.approved_at:
        decided = change.approved_at.isoformat()
    elif change.rejected_at:
        decided = change.rejected_at.isoformat()
    elif change.reversed_at:
        decided = change.reversed_at.isoformat()

    return {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "status": change.status,
        "payload": _with_coins_formatted(change.payload),
        "before": _with_coins_formatted(change.before),
        "applied": _with_coins_formatted(change.applied),
        "note": change.note,
        "review_url": _review_url(mcp_ctx, change.club, change),
        "created": change.created.isoformat() if change.created else None,
        "decided": decided,
        "decision_note": change.decision_note,
        "edited_payload": _with_coins_formatted(change.edited_payload),
        "effective_payload": _with_coins_formatted(effective_payload),
        "revision": change.revision,
        "changed_at": change.changed_at.isoformat() if change.changed_at else None,
        "target_type": target_type,
        "target_id": change.target_id,
        "created_id": created_id,
        "children": children,
    }


@agent_tool(read_only=True)
def list_proposed_changes(
    ctx,
    mcp_ctx: Context,
    status: str = "pending",
    kind: str = "",
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List proposed changes made by this connection.

    Only changes from this agent connection in this club are returned.
    Other connections and other clubs are never included.

    `status`: filter by status — pending, approved, rejected, reversed, or all
    (default: pending).
    `kind`: optional filter by kind — any registered change kind (e.g.,
    shop_create, shop_stock_update, downtime_action_create,
    downtime_action_update, downtime_action_retire, item_create, item_update,
    item_retire, rotation_create, rotation_update, rotation_retire,
    bundle, feature_request).
    `limit`: maximum rows to return, clamped to 1..100 (default: 25).
    `offset` defaults to 0; a negative offset is treated as 0. Results are
    ordered by created then id, so paging is stable: repeat with
    `offset += limit` until `has_more` is false to page to the end. The
    result includes `proposed_changes`, `total` (all rows matching the
    filters), `has_more`, `offset` and `limit`.

    Each row includes: proposed_change_id, kind, status, payload, before,
    applied, note, review_url, created, decided, decision_note,
    edited_payload, effective_payload, revision, changed_at, target_type,
    target_id, created_id, and children (when present). Bundle children
    (parent IS NOT NULL) never appear as rows; their created ids are reported
    on the parent row via `children`.

    While a proposal is pending and an admin has edited it, `edited_payload`
    contains the admin's saved edits (not yet applied). The agent can read
    these before calling `update_pending_proposal`. After the agent updates
    the proposal, the admin's edits are moved to `replaced_edits` on the
    proposal and `edited_payload` is cleared.
    """
    if status != "all" and status not in VALID_STATUSES:
        raise ToolError(f"status must be one of: {', '.join(sorted(VALID_STATUSES))}.")
    if kind and kind not in _valid_kinds():
        raise ToolError(f"kind must be one of: {', '.join(sorted(_valid_kinds()))}.")

    qs = (
        ProposedChange.objects.for_club(ctx.club)
        .filter(connection=ctx.connection, parent__isnull=True)
        .select_related("club", "target_content_type")
        .prefetch_related("children")
    )
    if status != "all":
        qs = qs.filter(status=status)
    if kind:
        qs = qs.filter(kind=kind)

    rows, meta = paginate(qs.order_by("-created", "-pk"), limit, offset)

    return {
        "status": status,
        "kind": kind or None,
        "limit": meta["limit"],
        "offset": meta["offset"],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "proposed_changes": [_serialize_change(c, mcp_ctx) for c in rows],
    }
