"""Agent tools: propose magic entitlement changes (A48)."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import serialize_change, submit_proposal
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.mcp.server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


@agent_tool
def propose_starting_magic_entitlement(
    ctx,
    mcp_ctx: Context,
    min_level: int | None = None,
    max_level: int | None = None,
    rarities: list[dict] | None = None,
    template: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose the full magic entitlement list for one level band.

    The proposal replaces the band's full rarity list. It does nothing until a
    club admin approves it. Bands are fixed: levels 2-4, 5-10, 11-16, 17-20.
    Level 1 gets no magic items.

    `rarities` is a non-empty list of {"rarity": rarity, "count": n}. Rarity is
    one of the five magic rarities: common, uncommon, rare, very_rare, legendary.
    Count is a whole number from 1 to 99 and each rarity may appear once. Send an
    empty list only through propose_starting_level_remove(table="magic").

    `template` is optional and names a starting equipment template
    (case-insensitive). Blank uses the club's active template; the template is
    resolved now and stored. An unknown name is refused with the club's template
    names. Nothing touches another club.

    Approval is refused if the band changed since the proposal. Undo restores the
    previous rows, or removes them when the proposal created the band, and refuses
    if the band changed since approval.

    At most 20 pending starting_magic_entitlement proposals per connection.
    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")

    raw: dict[str, Any] = {}
    if template:
        raw["template"] = template
    if min_level is not None:
        raw["min_level"] = min_level
    if max_level is not None:
        raw["max_level"] = max_level
    if rarities is not None:
        raw["rarities"] = rarities

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_magic_entitlement",
        "magic entitlement",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
