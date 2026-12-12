"""Agent tools: propose level grant/remove changes (A47)."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import serialize_change, submit_proposal
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.mcp.server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


@agent_tool
def propose_starting_level_grant(
    ctx,
    mcp_ctx: Context,
    min_level: int,
    max_level: int,
    coins_cp: int,
    coin_bag_item_id: int | None = None,
    template: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a flat coin grant and an optional coin bag for a level band.

    The proposal sets one band of levels (2 to 20) to flat `coins_cp` and
    optionally a coin bag item. It does nothing until a club admin approves it.
    The table keeps one row per level; approval writes one row per level in the
    band. Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.

    A grant needs `coins_cp` above 0 or a coin bag, or both. `coin_bag_item_id`
    must be a coin bag of this club (a container item with a coin range) that is
    not retired; a plain item, a retired bag, or another club's bag is refused.

    The band may cover free levels or whole existing bands. A band that cuts
    through an existing band is refused, naming both bands.

    `template` is optional and names a starting equipment template
    (case-insensitive). Blank uses the club's active template; the template is
    resolved now and stored. An unknown name is refused with the club's template
    names. Nothing touches another club.

    Approval is refused if a level row in the band changed since the proposal.
    Undo restores the previous rows, or removes them when the proposal created
    them, and refuses if a row changed since approval.

    At most 20 pending starting_level_grant proposals per connection.
    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")

    raw: dict[str, Any] = {
        "min_level": min_level,
        "max_level": max_level,
        "coins_cp": coins_cp,
    }
    if coin_bag_item_id is not None:
        raw["coin_bag_item_id"] = coin_bag_item_id
    if template:
        raw["template"] = template

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_level_grant",
        "starting level grant",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )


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
    """Propose removing a starting level row (coins or magic).

    `table`: must be "coins" or "magic". Routes to the correct kind. For
    "coins" the band must match one existing level band of the template
    exactly; a non-matching band is refused with the existing bands listed.

    `template`: optional template id. If omitted, uses the active template.
    `min_level`: minimum level (inclusive, 2 to 20).
    `max_level`: maximum level (inclusive, 2 to 20).
    `note`: optional note for the club admin (max 2000 chars).
    `idempotency_key`: optional key to deduplicate proposals (max 200 chars).

    Undo restores the removed band, and refuses if a row changed since
    approval.
    """
    if table not in ("coins", "magic"):
        raise ToolError('table must be "coins" or "magic"')

    kind = "starting_level_remove" if table == "coins" else "starting_magic_remove"

    raw: dict[str, Any] = {}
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
        _serialize_change,
        dedupe=None,
    )
