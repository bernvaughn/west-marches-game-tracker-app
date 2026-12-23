"""Agent tools: propose or remove a starting equipment background entry (A45, A46)."""

from functools import partial
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context
from pydantic import BeforeValidator

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


def _reject_bool(v):
    if isinstance(v, bool):
        raise ValueError("must be a whole number of copper pieces, not a boolean")
    return v


GoldOption = Annotated[int | Literal["keep"] | None, BeforeValidator(_reject_bool)]


@agent_tool
def propose_starting_background_entry(
    ctx,
    mcp_ctx: Context,
    background: str,
    coins_cp: int,
    lines: list[dict],
    template: str = "",
    gold_option_cp: GoldOption = "keep",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a whole starting equipment background entry (replace or create).

    The proposal replaces the whole entry and its lines in one transaction.
    It does nothing until a club admin approves it on the review page.

    `background` is the background name (case-insensitive). An unknown or
    inactive background is refused. `coins_cp` is the coin amount in copper:
    10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.

    `lines` is the full equipment list: at most 50 lines, each
    {"item_id": int, "quantity": 1-99, "choice_group": str, "choice_option": str,
    "coins_cp": int}. `choice_group` is at most 50 characters, blank means a
    fixed line, and a choice group needs at least two options. Lines of one
    group with the same `choice_option` (at most 50 characters, only with a
    choice_group) form one option that grants all its lines; a choice line with
    no option is an option by itself. The first option is the default. An item
    may sit in two options. `coins_cp` (optional, 0 or more) is copper the line
    adds when granted. Retired items are refused.

    `gold_option_cp` is optional: the copper a character may take instead of
    the kit (Option B, gold and no kit), 1 or more, so 5000 is 50 gp. Omit it
    to keep the entry's current amount (a new entry offers only the kit). Pass
    null to clear it so only the kit is offered.

    `template` is optional and names a starting equipment template
    (case-insensitive). Blank uses the club's active template; the template is
    resolved now and stored. An unknown name is refused. Nothing touches
    another club.

    Approval is refused if the entry changed since the proposal. Undo restores
    the previous entry, or removes the created one, and refuses if the entry
    changed since approval.

    At most 20 pending background entry proposals per connection.
    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)

    raw: dict[str, Any] = {
        "background": background,
        "coins_cp": coins_cp,
        "lines": lines,
    }
    if template:
        raw["template"] = template
    if gold_option_cp != "keep":
        raw["gold_option_cp"] = gold_option_cp

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_background_entry",
        "starting background entry",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )


@agent_tool
def propose_starting_background_entry_remove(
    ctx,
    mcp_ctx: Context,
    entry_id: int,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose removing a starting equipment background entry (A46).

    The proposal deletes exactly one background entry and its lines. It does
    nothing until a club admin approves it on the review page. `entry_id` comes
    from list_starting_equipment; an id from another club is refused.

    Undo restores the entry with its background, coins and lines, and refuses
    if the background was re-used or the entry changed since approval.

    At most 20 pending remove background entry proposals per connection.
    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)

    raw: dict[str, Any] = {"entry_id": entry_id}

    return submit_proposal(
        ctx,
        mcp_ctx,
        "starting_background_entry_remove",
        "remove starting background entry",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
