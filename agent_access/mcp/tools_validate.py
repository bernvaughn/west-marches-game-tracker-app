"""Agent tool: validate a proposal payload without creating anything.

Read only. Club scoped. Use `describe_mcp` to see available kinds, their payload
fields, and the limits that apply.
"""

from typing import Any

from agent_access.mcp.server import agent_tool
from agent_access.services import validate as validate_service


@agent_tool(read_only=True)
def validate(
    ctx,
    kind: str,
    payload: dict,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Validate a proposal payload for the given kind.

    This tool checks every rule that the corresponding `propose_*` tool would
    enforce, but it writes nothing: no ProposedChange row, no audit log entry,
    no idempotency key consumed.

    Returns a structured result with:
    - valid: true if no errors, false otherwise
    - errors: list of error messages (all collected at once)
    - warnings: list of warnings (idempotency key reuse, pending duplicate name, similar item names)
    - cleaned: the validated payload (empty if errors)
    - diff: list of {label, before, after} showing what would change
    - pending: {count, cap} of pending proposals for this connection and kind
    - similar_items: list of {name, matches[]} where each match has name and
      item_id or proposed_change_id

    Use `describe_mcp` to list all registered kinds and their payload fields.
    """
    result = validate_service.validate_proposal(
        connection=ctx.connection,
        kind_key=kind,
        payload=payload,
        note=note,
        idempotency_key=idempotency_key,
    )

    # ToolError is for MCP-level errors (auth, bad args); validation errors go in result
    return result
