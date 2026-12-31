"""Agent tools: read character options and propose changes to them.

A proposal never changes an option. A club admin must approve it first, and
only a club admin's connection may propose.
"""

from functools import partial
from typing import Annotated, Any

from mcp.server.mcpserver import Context
from pydantic import BeforeValidator

from agent_access.change_kinds.character_option import OPTION_TYPES, RANGE_KEYS
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_NOTE
from agent_access.mcp.paging import paginate, paginate_list
from character_options.kinds import KINDS
from character_options.models import PROMPT_FIELDS

from ._common import serialize_change, submit_proposal
from .server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


def _reject_bool(value):
    if isinstance(value, bool):
        raise ValueError("hit_die must be 6, 8, 10 or 12, not true or false.")
    return value


def _reject_bool_speed(value):
    if isinstance(value, bool):
        raise ValueError("speed must be a whole number of feet, not true or false.")
    return value


def _reject_bool_range(value):
    if isinstance(value, bool):
        raise ValueError("A usual height or weight must be a whole number, not true or false.")
    return value


SpeedParam = Annotated[int | str | None, BeforeValidator(_reject_bool_speed)]
RangeParam = Annotated[int | str | None, BeforeValidator(_reject_bool_range)]


def _row(slug, option, with_prompts=False):
    row = {
        "option_id": option.pk,
        "option_type": slug,
        "name": option.name,
        "is_active": option.is_active,
        "sort_order": option.sort_order,
        "edition": option.edition,
        "is_srd": option.is_srd,
        "srd_edited": option.srd_edited,
    }
    if slug == "classes":
        row["hit_die"] = option.hit_die
    if slug == "species":
        row["speed"] = option.speed
        row["sizes"] = list(option.sizes or [])
        row["speeds"] = dict(option.speeds or {})
        for key in RANGE_KEYS:
            row[key] = getattr(option, key)
    if slug == "backgrounds" and with_prompts:
        for field, key in PROMPT_FIELDS.items():
            row[key] = option.prompt_lines(field)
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
    name is in SRD 5.1 or SRD 5.2.1), srd_edited (true when the club changed a
    seeded field of an SRD row). A class row also has hit_die (6, 8, 10 or 12,
    null when not set). A species row also has speed (walking feet, null when
    not set), sizes (list of tiny, small, medium, large) and speeds (swim, fly
    and climb: feet, or "walk" for equal to walking speed), and the usual
    ranges usual_height_min_in, usual_height_max_in, usual_weight_min_lb and
    usual_weight_max_lb (whole inches and pounds, null when not set). A background
    row has its idea prompts (personality_traits_prompts, ideals_prompts,
    bonds_prompts, flaws_prompts: lists of strings) only when `option_type` is
    backgrounds; the mixed list leaves them out to stay light. Rows are
    ordered by type (species, classes, backgrounds), then sort_order, name, id.
    Returns total, has_more, offset and limit. Use offset to page.
    """
    option_type = (option_type or "").strip()
    if option_type and option_type not in OPTION_TYPES:
        raise ToolError(f"option_type must be one of: {', '.join(OPTION_TYPES)}.")
    if option_type:
        rows, meta = paginate(_options(ctx.club, option_type, active_only), limit, offset)
        out = [_row(option_type, o, with_prompts=True) for o in rows]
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
    speed: SpeedParam = None,
    sizes: list[Any] | None = None,
    speeds: dict[str, Any] | None = None,
    usual_height_min_in: RangeParam = None,
    usual_height_max_in: RangeParam = None,
    usual_weight_min_lb: RangeParam = None,
    usual_weight_max_lb: RangeParam = None,
    personality_traits_prompts: list[Any] | None = None,
    ideals_prompts: list[Any] | None = None,
    bonds_prompts: list[Any] | None = None,
    flaws_prompts: list[Any] | None = None,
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
    only for a class; species and backgrounds refuse it. `speed` (walking feet,
    0 to 120), `sizes` (tiny, small, medium, large) and `speeds` (swim, fly,
    climb: feet 0 to 120 or "walk") are for a species only; classes and
    backgrounds refuse them. Also for a species only: `usual_height_min_in` and
    `usual_height_max_in` (whole inches, 1 to 360) and `usual_weight_min_lb` and
    `usual_weight_max_lb` (whole pounds, 1 to 5000), US units. Give both ends of
    a pair or neither; the lowest must not be above the highest. For a background
    only: `personality_traits_prompts`, `ideals_prompts`, `bonds_prompts` and
    `flaws_prompts`, each a list of at most 5 prompts of 200 characters or fewer.
    Other types refuse these. Every problem is reported at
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
    for key, value in (
        ("speed", speed),
        ("sizes", sizes),
        ("speeds", speeds),
        ("usual_height_min_in", usual_height_min_in),
        ("usual_height_max_in", usual_height_max_in),
        ("usual_weight_min_lb", usual_weight_min_lb),
        ("usual_weight_max_lb", usual_weight_max_lb),
        ("personality_traits_prompts", personality_traits_prompts),
        ("ideals_prompts", ideals_prompts),
        ("bonds_prompts", bonds_prompts),
        ("flaws_prompts", flaws_prompts),
    ):
        if value is not None:
            raw[key] = value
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
    speed: SpeedParam = None,
    sizes: list[Any] | None = None,
    speeds: dict[str, Any] | None = None,
    usual_height_min_in: RangeParam = None,
    usual_height_max_in: RangeParam = None,
    usual_weight_min_lb: RangeParam = None,
    usual_weight_max_lb: RangeParam = None,
    personality_traits_prompts: list[Any] | None = None,
    ideals_prompts: list[Any] | None = None,
    bonds_prompts: list[Any] | None = None,
    flaws_prompts: list[Any] | None = None,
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
    send "" to clear it. For a species only: `speed` is walking feet 0 to 120 ("" clears),
    `sizes` is a list of tiny, small, medium or large ([] clears), and `speeds`
    is a map of swim, fly or climb to feet or "walk" ({} clears). `speeds`
    replaces the whole map, so send every speed the species keeps. Also for a
    species only: `usual_height_min_in` and `usual_height_max_in` (whole inches,
    1 to 360) and `usual_weight_min_lb` and `usual_weight_max_lb` (whole pounds,
    1 to 5000), US units; "" clears one. Give both ends of a pair or neither (the
    stored end counts for an end you leave out); the lowest must not be above the
    highest. For a background only: `personality_traits_prompts`, `ideals_prompts`,
    `bonds_prompts` and `flaws_prompts`, each a list of at most 5 prompts of 200
    characters or fewer; [] clears the field and a field left out keeps its value.
    Other types refuse these fields. The name has at most 60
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
        ("speed", speed),
        ("sizes", sizes),
        ("speeds", speeds),
        ("usual_height_min_in", usual_height_min_in),
        ("usual_height_max_in", usual_height_max_in),
        ("usual_weight_min_lb", usual_weight_min_lb),
        ("usual_weight_max_lb", usual_weight_max_lb),
        ("personality_traits_prompts", personality_traits_prompts),
        ("ideals_prompts", ideals_prompts),
        ("bonds_prompts", bonds_prompts),
        ("flaws_prompts", flaws_prompts),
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
