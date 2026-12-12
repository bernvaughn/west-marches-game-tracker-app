"""Agent tools: propose class entry changes.

This module will be filled in by a later child (C3).
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import serialize_change, submit_proposal
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.mcp.server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


@agent_tool
def propose_starting_class_entry(
    ctx,
    mcp_ctx: Context,
    class_name,
    min_level,
    max_level,
    coins_cp,
    lines,
    template="",
    entry_id=None,
    note="",
    idempotency_key="",
) -> dict[str, Any]:
    """Propose a whole class entry (replace or create).

    The proposal replaces the whole entry and its lines in one transaction.
    It does nothing until a club admin approves it.

    `class_name`: Name of the class (case-insensitive).
    `min_level`/`max_level`: Level range (1-20, min <= max).
    `coins_cp`: Base coins for this class (copper).
    `lines`: List of line dicts. Each must have exactly one of item_id (int) or item_ref (str matching TEMP_ID_RE). quantity 1-99. Optional choice_group (str, max 50 chars, blank means fixed).
        - item_id: integer ID of an Item.
        - item_ref: temporary ID matching ^\\$[a-z][a-z0-9_]{{0,38}}$ (for bundle children).
        - quantity: integer 1-99.
        - choice_group: string max 50 chars, blank means fixed (player picks one from a group).
    `template`: optional template name (case-insensitive). Blank uses the active template.
    `entry_id`: optional entry ID. If provided, must match existing entry in the template.
    `note`: optional note (max 2000 chars).
    `idempotency_key`: optional key for replay protection (max 200 chars).

    At most 20 pending proposals per connection.
    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")

    raw: dict[str, Any] = {}
    if template is not None and template.strip():
        raw["template"] = template.strip()
    if min_level is not None:
        raw["min_level"] = min_level
    if max_level is not None:
        raw["max_level"] = max_level
    if entry_id is not None:
        raw["entry_id"] = entry_id
    if note is not None and note.strip():
        raw["note"] = note.strip()
    if idempotency_key is not None and idempotency_key.strip():
        raw["idempotency_key"] = idempotency_key.strip()

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_class_entry",
        "starting class entry",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )


@agent_tool
def propose_starting_class_entry_remove(
    ctx,
    mcp_ctx: Context,
    entry_id,
    note="",
    idempotency_key="",
) -> dict[str, Any]:
    """Propose removing a class entry.

    The proposal deletes exactly one class entry and its lines.

    `entry_id`: ID of the class entry to remove.
    `note`: optional note (max 2000 chars).
    `idempotency_key`: optional key for replay protection (max 200 chars).

    At most 20 pending proposals per connection.
    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")

    raw = {"entry_id": entry_id}
    if note is not None and note.strip():
        raw["note"] = note.strip()
    if idempotency_key is not None and idempotency_key.strip():
        raw["idempotency_key"] = idempotency_key.strip()

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_class_entry_remove",
        "remove starting class entry",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )