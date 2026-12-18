"""Agent tools: read character options and propose changes to them.

A proposal never changes an option. A club admin must approve it first, and
only a club admin's connection may propose.
"""

from functools import partial
from typing import Annotated, Any

from mcp.server.mcpserver import Context
from pydantic import BeforeValidator

from agent_access.change_kinds.character_option import OPTION_TYPES
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.mcp.paging import paginate, paginate_list
from character_options.kinds import KINDS

from ._common import serialize_change, submit_proposal
from .server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


def _reject_bool(value):
    if isinstance(value, bool):
        raise ValueError("hit_die must be 6, 8, 10 or 12, not true or false.")
    return value


def _row(slug, option):
    row = {
        "option_id": option.pk,
        "option_type": slug,
        "name": option.name,
        "is_active": option.is_active,
        "sort_order": option.sort_order,
        "edition": option.edition,
        "is_srd": option.is_srd,
    }
    if slug == "classes":
        row["hit_die"] = option.hit_die
    return row


def _options(club, slug, active_only):
    qs = KINDS[slug].model.objects.for_club(club)
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("sort_order", "name", "id")


@agent_tool(read_only=True)
def list_character_options(
    ctx,
    option_type: str = "",
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List the species, classes and backgrounds of this club.

    Read only. Club scoped. Any connection may read. Nothing a proposal does
    shows here until a club admin approves it.

    `option_type`: empty lists all three types, or one of species, classes,
    backgrounds. `active_only`: when true, hide deactivated options.

    Each row: option_id, option_type, name, is_active, sort_order, edition
    (empty means both editions, else "2014" or "2024"), is_srd (true when the
    name is in SRD 5.1 or SRD 5.2.1). A class row also has hit_die (6, 8, 10 or 12,
    null when not set). Rows are
    ordered by type (species, classes, backgrounds), then sort_order, name, id.
    Returns total, has_more, offset and limit. Use offset to page.
    """
    option_type = (option_type or "").strip()
    if option_type and option_type not in OPTION_TYPES:
        raise ToolError(f"option_type must be one of: {', '.join(OPTION_TYPES)}.")
    if option_type:
        rows, meta = paginate(_options(ctx.club, option_type, active_only), limit, offset)
        out = [_row(option_type, o) for o in rows]
    else:
        everything = [
            _row(slug, o) for slug in OPTION_TYPES for o in _options(ctx.club, slug, active_only)
        ]
        out, meta = paginate_list(everything, limit, offset)
    return {"options": out, **meta}


def _check_lengths(note, idempotency_key):
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")


@agent_tool()
def propose_character_option(
    ctx,
    mcp_ctx: Context,
    option_type: str = "",
    name: str = "",
    sort_order: int | None = None,
    edition: str | None = None,
    hit_die: int | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new species, class or background.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused.

    `option_type` is species, classes or backgrounds. The name has at most 60
    characters and is unique per club and type, ignoring case. `sort_order`
    is optional. `edition` is 2014, 2024 or both (empty means both). The name
    stays unique in the club across editions. `hit_die` is 6, 8, 10 or 12 and
    only for a class; species and backgrounds refuse it. Every problem is reported at
    once. At most 20 pending character_option_create proposals per connection.

    Limits: name 60 chars, note 2000 chars, idempotency_key 200 chars.
    """
    _check_lengths(note, idempotency_key)
    raw: dict[str, Any] = {"option_type": option_type, "name": name}
    if sort_order is not None:
        raw["sort_order"] = sort_order
    if edition is not None:
        raw["edition"] = edition
    if hit_die is not None:
        raw["hit_die"] = hit_die
    return submit_proposal(
        ctx,
        mcp_ctx,
        "character_option_create",
        "character option",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )


@agent_tool()
def propose_character_option_update(
    ctx,
    mcp_ctx: Context,
    option_type: str = "",
    option_id: int | None = None,
    name: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
    edition: str | None = None,
    hit_die: Annotated[int | str | None, BeforeValidator(_reject_bool)] = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a rename, a new order, or a deactivate or reactivate.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused.

    Name the option by `option_type` and `option_id` (from list_character_options).
    Send only what changes: `name` renames, `sort_order` reorders, and
    `is_active` false deactivates or true reactivates. `edition` is 2014, 2024
    or both (empty means both); leave it out to keep the row's value. An
    edition change is refused when a feature or subclass of the option has an
    edition the new one does not cover. `hit_die` is 6, 8, 10 or 12, classes only;
    send "" to clear it. The name has at most 60
    characters and is unique per club and type, ignoring case. Undo restores
    the earlier state. Every problem is reported at once. At most 20 pending
    character_option_update proposals per connection.

    Limits: name 60 chars, note 2000 chars, idempotency_key 200 chars.
    """
    _check_lengths(note, idempotency_key)
    raw: dict[str, Any] = {"option_type": option_type}
    if option_id is not None:
        raw["option_id"] = option_id
    for key, value in (
        ("name", name),
        ("sort_order", sort_order),
        ("is_active", is_active),
        ("edition", edition),
        ("hit_die", hit_die),
    ):
        if value is not None:
            raw[key] = value
    return submit_proposal(
        ctx,
        mcp_ctx,
        "character_option_update",
        "character option",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=None,
    )
