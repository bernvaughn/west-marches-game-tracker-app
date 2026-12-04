"""Agent tools: list proposed changes.

Agents can only look up and propose changes. Nothing changes until a club admin approves it.
"""

from typing import Any

from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.mcp.limits import CHANGE_STATUSES, LIST_STATUS_ALL, MAX_LIMIT
from agent_access.models import ProposedChange

from .server import ToolError, agent_tool

VALID_STATUSES = set(CHANGE_STATUSES) | {LIST_STATUS_ALL}
VALID_KINDS = {
    "shop_create",
    "shop_stock_update",
    "downtime_action_create",
    "downtime_action_update",
    "downtime_action_retire",
    "feature_request",
    "item_create",
    "item_update",
    "item_retire",
}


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
def list_proposed_changes(
    ctx,
    mcp_ctx: Context,
    status: str = "pending",
    kind: str = "",
    limit: int = 25,
) -> dict[str, Any]:
    """List proposed changes made by this connection.

    Only changes from this agent connection in this club are returned.
    Other connections and other clubs are never included.

    `status`: filter by status — pending, approved, rejected, reversed, or all (default: pending).
    `kind`: optional filter by kind — shop_create, shop_stock_update,
            downtime_action_create, downtime_action_update, downtime_action_retire,
            feature_request, item_create, item_update, item_retire.
    `limit`: maximum rows to return, clamped to 1..100 (default: 25).

    Each row includes: proposed_change_id, kind, status, payload, before, applied, note,
    review_url, created, decided.
    """
    if status != "all" and status not in VALID_STATUSES:
        raise ToolError(f"status must be one of: {', '.join(sorted(VALID_STATUSES))}.")
    if kind and kind not in VALID_KINDS:
        raise ToolError(f"kind must be one of: {', '.join(sorted(VALID_KINDS))}.")

    limit = max(1, min(int(limit), MAX_LIMIT))

    qs = ProposedChange.objects.for_club(ctx.club).filter(connection=ctx.connection)
    if status != "all":
        qs = qs.filter(status=status)
    if kind:
        qs = qs.filter(kind=kind)

    changes = qs.order_by("-created", "-pk")[:limit]

    return {
        "status": status,
        "kind": kind or None,
        "limit": limit,
        "proposed_changes": [_serialize_change(c, mcp_ctx) for c in changes],
    }
