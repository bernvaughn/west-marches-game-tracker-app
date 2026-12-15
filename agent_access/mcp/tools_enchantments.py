"""Agent tool: propose a new enchantment (A54)."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change)


@agent_tool
def propose_enchantment(
    ctx,
    mcp_ctx: Context,
    name_pattern: str,
    flat_cp: int = 0,
    rarity: str = "",
    description: str = "",
    traits: str = "",
    gm_details: str = "",
    tags_added: list[str] | None = None,
    tags_removed: list[str] | None = None,
    require_all: list[str] | None = None,
    require_any: list[str] | None = None,
    require_none: list[str] | None = None,
    no_starting_equipment: bool = False,
    cannot_be_removed: bool = False,
    choice_label: str = "",
    choices: list[str] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new enchantment for the club catalogue.

    `name_pattern` must contain {base} exactly once, for example "{base} +1".
    `flat_cp` is the flat price added per base item.
    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    `rarity` is blank or a magic rarity. `description`, `traits` and `gm_details` are text.
    `tags_added`, `tags_removed`, `require_all`, `require_any` and `require_none` list
    existing, non-retired club tag names (case-insensitive). Unknown tags are refused.
    `no_starting_equipment` and `cannot_be_removed` are flags. `choices` needs a
    `choice_label`. The name pattern must not match another enchantment in the club.
    Nothing changes until a club admin approves it.

    Limits: note 2000 chars, idempotency_key 200 chars.
    """
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw: dict[str, Any] = {
        "name_pattern": name_pattern,
        "flat_cp": flat_cp,
        "rarity": rarity,
        "description": description,
        "traits": traits,
        "gm_details": gm_details,
        "no_starting_equipment": no_starting_equipment,
        "cannot_be_removed": cannot_be_removed,
        "choice_label": choice_label,
    }
    for key, value in (
        ("tags_added", tags_added),
        ("tags_removed", tags_removed),
        ("require_all", require_all),
        ("require_any", require_any),
        ("require_none", require_none),
        ("choices", choices),
    ):
        if value is not None:
            raw[key] = value
    return submit_proposal(
        ctx,
        mcp_ctx,
        "enchantment_create",
        "enchantment",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name_pattern", name_pattern),
    )
