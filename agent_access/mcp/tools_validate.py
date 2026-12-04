"""Agent tool: validate a proposal payload without creating anything.

Read only. Club scoped. Use `describe_mcp` to see available kinds, their payload
fields, and the limits that apply.
"""

from typing import Any

from agent_access.mcp.server import ToolError, agent_tool
from agent_access.services import validate as validate_service


@agent_tool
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
    - warnings: list of warnings (idempotency key reuse, pending duplicate name)
    - cleaned: the validated payload (empty if errors)
    - diff: list of {label, before, after} showing what would change
    - pending: {count, cap} of pending proposals for this connection and kind

    Use `describe_mcp` to list all registered kinds and their payload fields.
    """
    from agent_access.change_kinds import ChangeInvalid
    from agent_access.change_kinds import get as get_kind

    # Validate kind exists (gives a clean error message)
    try:
        get_kind(kind)
    except ChangeInvalid as exc:
        raise ToolError(str(exc)) from exc

    result = validate_service.validate_proposal(
        connection=ctx.connection,
        kind_key=kind,
        payload=payload,
        note=note,
        idempotency_key=idempotency_key,
    )

    # ToolError is for MCP-level errors (auth, bad args); validation errors go in result
    return result
