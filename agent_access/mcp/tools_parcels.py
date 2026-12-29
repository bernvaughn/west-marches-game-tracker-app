"""Agent tools: read loot parcels and propose parcels, changes and placements.

A proposal never changes a parcel. A GM or club admin must approve it on the site first.
Only a GM's or club admin's connection can use these tools.
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from accounts.permissions import is_club_admin, is_game_master
from ledger.coins import format_coins
from ledger.models import LootParcel
from ledger.parcels import parcel_total_cp

from ._common import check_text_args, serialize_change, submit_proposal, to_whole_number
from .paging import paginate
from .server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True)

NOT_ALLOWED = "Only a GM's or club admin's connection can see loot parcels."

_FIELDS_HELP = """\
Coins are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
`kind` is "each" (every character gets it) or "shared" (the table divides it).
`one_time` true means a table can give it out only once.
`lines` is a list of {"item_id", "quantity" (>= 1)}, at most 50 rows. It replaces the
whole list when given. A parcel needs coins or at least one item.
`location_id` places the parcel at a club map location.
Nothing changes until a GM or club admin approves the proposal on the site.
"""


def _with_field_help(fn):
    fn.__doc__ = fn.__doc__.rstrip() + "\n\n" + _FIELDS_HELP
    return fn


def _require_gm(ctx) -> None:
    if not (is_game_master(ctx.user, ctx.club) or is_club_admin(ctx.user, ctx.club)):
        raise ToolError(NOT_ALLOWED)


def _parcel_row(parcel: LootParcel) -> dict[str, Any]:
    location = parcel.location
    total = parcel_total_cp(parcel)
    return {
        "id": parcel.pk,
        "name": parcel.name,
        "kind": {"key": parcel.kind, "label": parcel.get_kind_display()},
        "one_time": parcel.one_time,
        "given_out": parcel.is_given_out,
        "given_out_session_id": (
            parcel.given_out_wrapup.session_id if parcel.given_out_wrapup else None
        ),
        "location": (
            {
                "id": location.pk,
                "name": location.name,
                "map_id": location.tile.map_id,
                "map_name": location.tile.map.name,
            }
            if location
            else None
        ),
        "coins": parcel.coins,
        "coins_formatted": format_coins(parcel.coins),
        "lines": [
            {
                "item_id": line.item_id,
                "item_name": line.item.name,
                "quantity": line.quantity,
            }
            for line in parcel.lines.all()
        ],
        "total_value_cp": total,
        "total_value_formatted": format_coins(total),
    }


@agent_tool(read_only=True)
def list_parcels(
    ctx,
    location_id: int | None = None,
    given_out: bool | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List this club's loot parcels. Only a GM's or club admin's connection can.

    A parcel is a pile of coins and items that a GM gives out. Filter with
    `location_id` (parcels placed there) and `given_out` (true or false). `limit` is
    clamped to 1..100 (default 25). Repeat with `offset += limit` until `has_more` is
    false. The result has `parcels`, `total`, `has_more`, `offset` and `limit`. Each parcel
    has `id`, `name`, `kind` ({key, label}), `one_time`, `given_out`,
    `given_out_session_id`, `location` ({id, name, map_id, map_name} or null), `coins`
    (copper), `coins_formatted`, `lines` ([{item_id, item_name, quantity}]),
    `total_value_cp` and `total_value_formatted`.
    """
    _require_gm(ctx)
    qs = (
        LootParcel.objects.for_club(ctx.club)
        .select_related("location__tile__map", "given_out_wrapup")
        .prefetch_related("lines__item")
        .order_by("name", "pk")
    )
    if location_id is not None:
        qs = qs.filter(location_id=location_id)
    if given_out is not None:
        qs = qs.filter(given_out_wrapup__isnull=not given_out)
    rows, meta = paginate(qs, limit, offset)
    return {
        "parcels": [_parcel_row(p) for p in rows],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "offset": meta["offset"],
        "limit": meta["limit"],
    }


@agent_tool()
@_with_field_help
def propose_parcel(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    kind: str = "each",
    one_time: bool = False,
    coins: int | None = None,
    lines: list[dict] | None = None,
    location_id: int | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new loot parcel. Never creates a parcel; a GM or club admin must approve it.

    A repeat name that is still pending, or a repeat idempotency key, returns that
    proposal with created: false.
    """
    _require_gm(ctx)
    name = check_text_args(name=name, note=note, idempotency_key=idempotency_key)
    raw: dict[str, Any] = {"name": name, "kind": kind, "one_time": one_time}
    for key, value in (
        ("coins", to_whole_number(coins, "coins")),
        ("lines", lines),
        ("location_id", to_whole_number(location_id, "location_id")),
    ):
        if value is not None:
            raw[key] = value
    return submit_proposal(
        ctx,
        mcp_ctx,
        "parcel_create",
        "parcel",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


@agent_tool()
@_with_field_help
def propose_parcel_update(
    ctx,
    mcp_ctx: Context,
    parcel_id: int,
    name: str | None = None,
    kind: str | None = None,
    one_time: bool | None = None,
    coins: int | None = None,
    lines: list[dict] | None = None,
    location_id: int | None = None,
    clear_location: bool = False,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a change to one parcel that is not given out, found by parcel_id (list_parcels).

    Give at least one field to change. `clear_location` true takes the parcel off the map;
    do not send it with `location_id`. A repeat parcel_id that is still pending (an update
    or a placement), or a repeat idempotency key, returns that proposal with created: false.
    """
    _require_gm(ctx)
    name = check_text_args(
        name=name, name_required=False, note=note, idempotency_key=idempotency_key
    )
    if clear_location and location_id is not None:
        raise ToolError("Send either location_id or clear_location, not both.")
    raw: dict[str, Any] = {"parcel_id": parcel_id}
    for key, value in (
        ("name", name or None),
        ("kind", kind),
        ("one_time", one_time),
        ("coins", to_whole_number(coins, "coins")),
        ("lines", lines),
        ("location_id", to_whole_number(location_id, "location_id")),
    ):
        if value is not None:
            raw[key] = value
    if clear_location:
        raw["location_id"] = None
    if len(raw) == 1:
        raise ToolError(
            "At least one of name, kind, one_time, coins, lines, location_id or "
            "clear_location must be provided."
        )
    return submit_proposal(
        ctx,
        mcp_ctx,
        "parcel_update",
        "parcel update",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("parcel_id", parcel_id),
    )


@agent_tool()
def propose_parcel_placement(
    ctx,
    mcp_ctx: Context,
    parcel_id: int,
    location_id: int,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose placing a parcel at a map location, so the table can find it there.

    `parcel_id` comes from list_parcels. `location_id` is a club map location. Nothing
    changes until a GM or club admin approves the proposal on the site. It is a parcel
    change that sets only the location, so it shares a pending slot with
    propose_parcel_update: a repeat parcel_id that is still pending, or a repeat
    idempotency key, returns that proposal with created: false.
    """
    _require_gm(ctx)
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw = {
        "parcel_id": parcel_id,
        "location_id": to_whole_number(location_id, "location_id"),
    }
    return submit_proposal(
        ctx,
        mcp_ctx,
        "parcel_update",
        "parcel placement",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("parcel_id", parcel_id),
    )
