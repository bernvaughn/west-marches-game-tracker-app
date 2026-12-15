"""Agent tools: propose an enchantment update or retire (A54). Stubs for later slices."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change)


@agent_tool
def propose_enchantment_update(
    ctx,
    mcp_ctx: Context,
    enchantment_id: int,
    name_pattern: str | None = None,
    flat_cp: int | None = None,
    rarity: str | None = None,
    description: str | None = None,
    traits: str | None = None,
    gm_details: str | None = None,
    tags_added: list[str] | None = None,
    tags_removed: list[str] | None = None,
    require_all: list[str] | None = None,
    require_any: list[str] | None = None,
    require_none: list[str] | None = None,
    no_starting_equipment: bool | None = None,
    cannot_be_removed: bool | None = None,
    choice_label: str | None = None,
    choices: list[str] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose changes to an existing enchantment. Only the fields you give change.

    `flat_cp` is in copper (10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp). Nothing
    changes until a club admin approves it.

    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw: dict[str, Any] = {"enchantment_id": enchantment_id}
    for key, value in (
        ("name_pattern", name_pattern),
        ("flat_cp", flat_cp),
        ("rarity", rarity),
        ("description", description),
        ("traits", traits),
        ("gm_details", gm_details),
        ("tags_added", tags_added),
        ("tags_removed", tags_removed),
        ("require_all", require_all),
        ("require_any", require_any),
        ("require_none", require_none),
        ("no_starting_equipment", no_starting_equipment),
        ("cannot_be_removed", cannot_be_removed),
        ("choice_label", choice_label),
        ("choices", choices),
    ):
        if value is not None:
            raw[key] = value
    return submit_proposal(
        ctx,
        mcp_ctx,
        "enchantment_update",
        "enchantment update",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )


@agent_tool
def propose_enchantment_retire(
    ctx,
    mcp_ctx: Context,
    enchantment_id: int,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose retiring an enchantment so it cannot make new enchanted items.

    Nothing changes until a club admin approves it.

    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    return submit_proposal(
        ctx,
        mcp_ctx,
        "enchantment_retire",
        "enchantment retire",
        {"enchantment_id": enchantment_id},
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
