"""Agent tool: propose an enchanted item (A56). Stub: a later slice builds the kind."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change)


@agent_tool
def propose_enchanted_item(
    ctx,
    mcp_ctx: Context,
    base_item_id: int,
    enchantment_id: int,
    choice: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose an enchanted item: one base item with one enchantment.

    `choice` is one of the enchantment's choices, when it has any. The price
    adds the enchantment's flat copper price to the base item's price. Nothing
    changes until a club admin approves it.

    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw: dict[str, Any] = {"base_item_id": base_item_id, "enchantment_id": enchantment_id}
    if choice:
        raw["choice"] = choice
    return submit_proposal(
        ctx,
        mcp_ctx,
        "enchanted_item_create",
        "enchanted item",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
