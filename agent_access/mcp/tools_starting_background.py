"""Agent tools: propose background entry changes."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import serialize_change, submit_proposal
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.mcp.server import ToolError, agent_tool


@agent_tool
def propose_starting_background_entry(
    ctx,
    mcp_ctx: Context,
    background: str = "",
    coins_cp: int = 0,
    lines: list = None,
    template: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """
    Propose a starting equipment background entry.

    Replaces the whole entry for a background in a template (or creates it).
    One entry per background per template. The template is resolved at proposal time.
    Requires admin approval. Pending proposal cap: 20.

    Args:
        background: Background name (must be active in this club).
        coins_cp: Coins in copper pieces (non-negative integer).
        lines: List of item lines. Each line: {"item_id": int, "quantity": 1-99, "choice_group": str?}.
            Max {MAX_STARTING_LINES} lines. At least one line required.
            Retired items are refused. Choice group needs 2+ lines.
        template: Template name (case-insensitive). Defaults to active template.
        note: Optional note for the admin (max {MAX_NOTE} chars).
        idempotency_key: Optional key to prevent duplicate proposals (max {MAX_IDEMPOTENCY_KEY} chars).

    Returns:
        {"proposal_id": int, "created": bool} or error.
    """
    # Validate note and key lengths
    if len(note) > MAX_NOTE:
        raise ToolError(f"Note exceeds {MAX_NOTE} characters")
    if len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"Idempotency key exceeds {MAX_IDEMPOTENCY_KEY} characters")

    raw = {
        "background": background,
        "coins_cp": coins_cp,
        "lines": lines or [],
        "template": template,
    }

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_background_entry",
        "starting background entry",
        raw,
        note,
        idempotency_key,
        partial(serialize_change),
        dedupe=None,
    )


@agent_tool
def propose_starting_background_entry_remove(
    ctx,
    mcp_ctx: Context,
    entry_id: int = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """
    Propose removal of a starting equipment background entry.

    The entry_id comes from list_starting_equipment. Requires admin approval.
    Pending proposal cap: 20.

    Args:
        entry_id: ID of the background entry to remove.
        note: Optional note for the admin (max {MAX_NOTE} chars).
        idempotency_key: Optional key to prevent duplicate proposals (max {MAX_IDEMPOTENCY_KEY} chars).

    Returns:
        {"proposal_id": int, "created": bool} or error.
    """
    # Validate note and key lengths
    if len(note) > MAX_NOTE:
        raise ToolError(f"Note exceeds {MAX_NOTE} characters")
    if len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"Idempotency key exceeds {MAX_IDEMPOTENCY_KEY} characters")

    if entry_id is None:
        raise ToolError("entry_id is required")

    raw = {
        "entry_id": entry_id,
    }

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_background_entry_remove",
        "starting background entry",
        raw,
        note,
        idempotency_key,
        partial(serialize_change),
        dedupe=None,
    )
