"""Agent tools: propose level grant/remove changes.

This module will be filled in by a later child (C5).
Contains the propose_starting_level_remove router.
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import serialize_change, submit_proposal
from agent_access.mcp.server import ToolError, agent_tool


@agent_tool
def propose_starting_level_remove(
    ctx,
    mcp_ctx: Context,
    table: str,
    template: int | None = None,
    min_level: int | None = None,
    max_level: int | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose removing a starting level grant (coins or magic).

    `table`: must be "coins" or "magic". Routes to the correct kind.
    `template`: optional template id. If omitted, uses the active template.
    `min_level`: minimum level (inclusive).
    `max_level`: maximum level (inclusive).
    `note`: optional note for the club admin (max 2000 chars).
    `idempotency_key`: optional key to deduplicate proposals (max 200 chars).

    With the current stubs, this always refuses "not built yet" and creates no ProposedChange.
    """
    if table not in ("coins", "magic"):
        raise ToolError('table must be "coins" or "magic"')

    kind = "starting_level_remove" if table == "coins" else "starting_magic_remove"

    raw = {}
    if template is not None:
        raw["template"] = template
    if min_level is not None:
        raw["min_level"] = min_level
    if max_level is not None:
        raw["max_level"] = max_level

    return submit_proposal(
        ctx,
        mcp_ctx,
        kind,
        f"starting {table} grant",
        raw,
        note,
        idempotency_key,
        partial(serialize_change),
        dedupe=None,
    )
