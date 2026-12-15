"""Agent tool: propose terrain for many map tiles (A75)."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change)


@agent_tool(feature="map")
def propose_map_terrain(
    ctx,
    mcp_ctx: Context,
    map_id: int,
    tiles: list[dict[str, Any]],
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose terrain for many tiles of one map in a single change.

    `tiles` is a list of {q, r, terrain} with 1 to 200 entries. `terrain` is a key from
    describe_mcp allowed_values.terrains, or an empty string to clear the terrain. Each
    position may appear once. A club admin approves it and can undo it. Read the
    current terrain first with get_map_terrain.

    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    return submit_proposal(
        ctx,
        mcp_ctx,
        "map_terrain",
        "map terrain",
        {"map_id": map_id, "tiles": tiles},
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
