"""Agent tools: propose create/update/retire quests.

A proposal never changes a Quest. A club admin must approve it first.
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
)

from ._common import (
    serialize_change,
    submit_proposal,
)
from .server import ToolError, agent_tool

COIN_UNIT_SENTENCE = (
    "Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50."
)

# Serializer: before_applied for before, applied fields (no coin formatting for rewards)
_serialize_change = partial(serialize_change, before_applied=True)


@agent_tool(feature="quests")
def propose_quest(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    max_completions: int | None = None,
    max_per_character: int | None = None,
    requirements: list[dict] | None = None,
    rewards: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
    building: str | None = None,
) -> dict[str, Any]:
    """Propose a new quest. It is not usable until a club admin approves it.

    Never creates a quest; a club admin must approve it first.

    Refused if an open quest in this club already has this name (case-insensitive).
    An open quest is one with no end date, or an end date on or after today.
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    `requirements` is a list of {"item_id" (or "item_ref"), "quantity" (>= 1)}.
    At least one requirement is required. Each item can appear only once.
    `rewards` is a list of {"item_id" (or "item_ref"), "quantity" (>= 1), "coins" (>= 0, copper)}.
    Each reward row needs an item (with quantity >= 1) or coins >= 1.
    At least one reward is required.

    `item_ref` is a temporary id (e.g., "$sword") that resolves to an item created
    earlier in the same bundle. Outside a bundle, only `item_id` works.

    Use a building key from describe_mcp allowed_values.buildings.
    An omitted or blank building uses guild_hall.

    Limits: name 200 chars, description 5000 chars, note 2000 chars.
    At most 20 pending quest_create proposals per connection.

    Units: Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(description or "") > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    if max_completions is not None:
        try:
            max_completions = int(max_completions)
        except (TypeError, ValueError) as err:
            raise ToolError("max_completions must be a whole number.") from err
    if max_per_character is not None:
        try:
            max_per_character = int(max_per_character)
        except (TypeError, ValueError) as err:
            raise ToolError("max_per_character must be a whole number.") from err

    raw = {"name": name}
    if building is not None:
        raw["building"] = building
    if description:
        raw["description"] = description
    if start_date:
        raw["start_date"] = start_date
    if end_date:
        raw["end_date"] = end_date
    if max_completions is not None:
        raw["max_completions"] = max_completions
    if max_per_character is not None:
        raw["max_per_character"] = max_per_character
    if requirements is not None:
        raw["requirements"] = requirements
    if rewards is not None:
        raw["rewards"] = rewards

    return submit_proposal(
        ctx,
        mcp_ctx,
        "quest_create",
        "quest",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


@agent_tool(feature="quests")
def propose_quest_update(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    max_completions: int | None = None,
    max_per_character: int | None = None,
    requirements: list[dict] | None = None,
    rewards: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
    building: str | None = None,
) -> dict[str, Any]:
    """Change named fields of one quest.

    Identifies the quest by name (case-insensitive). At least one of
    building, description, start_date, end_date, max_completions, max_per_character,
    requirements or rewards must be provided.
    Nothing changes until a club admin approves it.

    `requirements` replaces the whole list when provided; omit it to leave
    the list unchanged. Each requirement is {"item_id" (or "item_ref"), "quantity" (>= 1)}.
    At least one requirement must remain.
    `rewards` replaces the whole list when provided; omit it to leave
    the list unchanged. Each reward is {"item_id" (or "item_ref"),
      "quantity" (>= 1), "coins" (>= 0, copper)}.
    Each reward row needs an item (with quantity >= 1) or coins >= 1.
    At least one reward must remain.

    `item_ref` is a temporary id (e.g., "$sword") that resolves to an item created
    earlier in the same bundle. Outside a bundle, only `item_id` works.

    Refused if the quest changed since the proposal (stale) at approval time.

    Use a building key from describe_mcp allowed_values.buildings.
    Omit building to keep the current value.

    Limits: name 200 chars, description 5000 chars, note 2000 chars.
    At most 20 pending quest_update proposals per connection.

    Units: Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    if description is not None and len(description) > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if max_completions is not None:
        try:
            max_completions = int(max_completions)
        except (TypeError, ValueError) as err:
            raise ToolError("max_completions must be a whole number.") from err
    if max_per_character is not None:
        try:
            max_per_character = int(max_per_character)
        except (TypeError, ValueError) as err:
            raise ToolError("max_per_character must be a whole number.") from err

    raw = {"name": name}
    if building is not None:
        raw["building"] = building
    if description is not None:
        raw["description"] = description
    if start_date is not None:
        raw["start_date"] = start_date
    if end_date is not None:
        raw["end_date"] = end_date
    if max_completions is not None:
        raw["max_completions"] = max_completions
    if max_per_character is not None:
        raw["max_per_character"] = max_per_character
    if requirements is not None:
        raw["requirements"] = requirements
    if rewards is not None:
        raw["rewards"] = rewards

    if len(raw) == 1:
        raise ToolError(
            "At least one of building, description, start_date, end_date, "
            "max_completions, max_per_character, requirements or rewards "
            "must be provided."
        )

    return submit_proposal(
        ctx,
        mcp_ctx,
        "quest_update",
        "quest update",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


@agent_tool(feature="quests")
def propose_quest_retire(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    end_date: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Retire a quest by setting its end date (defaults to today).

    Never deletes a quest. Nothing changes until a club admin approves it.

    Identifies the quest by name (case-insensitive). Refused if the quest's
    end date changed since the proposal (stale) at approval time.

    Limits: name 200 chars, note 2000 chars.
    At most 20 pending quest_retire proposals per connection.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if end_date is not None:
        raw["end_date"] = end_date

    return submit_proposal(
        ctx,
        mcp_ctx,
        "quest_retire",
        "quest retire",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )
