"""Agent tools: read the club's goals (A119) and propose goals (A120).

A proposal never changes a ClubGoal. A club admin must approve it first.
"""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from accounts.permissions import is_club_admin, is_game_master
from goals.models import ClubGoal
from goals.progress import goal_needs, goal_percent

from ._common import check_text_args, serialize_change, submit_proposal, to_whole_number
from .paging import paginate
from .server import ToolError, agent_tool

_serialize_change = partial(serialize_change, before_applied=True)

STATUSES = ("open", "finished", "closed", "all")


def _iso(value):
    return value.isoformat() if value else None


def _rewards(goal, *, planned: bool) -> list[dict[str, Any]]:
    rows = goal.rewards.filter(opened_at__isnull=planned).select_related(
        "shop", "quest", "downtime_action", "location"
    )
    rows = rows.order_by("planned_at", "pk") if planned else rows.order_by("opened_at", "pk")
    out = []
    for row in rows:
        target = row.shop or row.quest or row.downtime_action or row.location
        entry: dict[str, Any] = {"kind": row.kind, "id": target.pk, "name": target.name}
        if planned:
            entry["planned_at"] = _iso(row.planned_at)
        else:
            entry["opened_at"] = _iso(row.opened_at)
        out.append(entry)
    return out


def _goal_row(goal: ClubGoal, can_manage: bool) -> dict[str, Any]:
    needs = goal_needs(goal)
    row = {
        "id": goal.pk,
        "name": goal.name,
        "description": goal.description,
        "building": {"key": goal.building, "label": goal.get_building_display()},
        "street_position": goal.street_position,
        "status": goal.status,
        "created": _iso(goal.created),
        "finished_at": _iso(goal.finished_at),
        "closed_at": _iso(goal.closed_at),
        "percent": goal_percent(goal, needs),
        "needs": [
            {
                "kind": n.kind,
                "label": n.label,
                "item_id": n.item.pk if n.item is not None else None,
                "needed": n.needed,
                "given": n.given,
                "remaining": n.remaining,
                "met": n.met,
            }
            for n in needs
        ],
        "opened_rewards": _rewards(goal, planned=False),
    }
    if can_manage:
        row["planned_rewards"] = _rewards(goal, planned=True)
    return row


def _can_manage(ctx) -> bool:
    return is_club_admin(ctx.user, ctx.club) or is_game_master(ctx.user, ctx.club)


@agent_tool(read_only=True, feature="goals")
def list_goals(ctx, status: str = "open", limit: int = 25, offset: int = 0) -> dict[str, Any]:
    """List this club's goals.

    `status` is "open" (default), "finished", "closed" or "all". `limit` is
    clamped to 1..100 (default 25). `offset` defaults to 0. Goals are ordered
    by street position then id: repeat with `offset += limit` until
    `has_more` is false. The result has `goals`, `total`, `has_more`,
    `offset` and `limit`. Each goal has the fields that `get_goal` returns.
    """
    status = (status or "open").strip().lower()
    if status not in STATUSES:
        raise ToolError(f"Unknown status '{status}'. Use 'open', 'finished', 'closed', or 'all'.")
    qs = ClubGoal.objects.for_club(ctx.club)
    if status != "all":
        qs = qs.filter(status=status)
    rows, meta = paginate(qs.order_by("street_position", "pk"), limit, offset)
    can_manage = _can_manage(ctx)
    return {
        "goals": [_goal_row(g, can_manage) for g in rows],
        "total": meta["total"],
        "has_more": meta["has_more"],
        "offset": meta["offset"],
        "limit": meta["limit"],
    }


@agent_tool(read_only=True, feature="goals")
def get_goal(ctx, goal_id: int) -> dict[str, Any]:
    """Get one goal of this club by ID.

    Returns `id`, `name`, `description`, `building` ({key, label}),
    `street_position`, `status` ("open", "finished" or "closed"), `created`,
    `finished_at`, `closed_at`, `percent`, `needs` (list of {kind, label,
    item_id, needed, given, remaining, met}) and `opened_rewards` (list of
    {kind, id, name, opened_at}). A club admin or GM connection also gets
    `planned_rewards` (list of {kind, id, name, planned_at}); other
    connections do not get that key.
    """
    try:
        goal = ClubGoal.objects.for_club(ctx.club).get(pk=goal_id)
    except ClubGoal.DoesNotExist:
        raise ToolError(f"No goal with id {goal_id} in this club.") from None
    return _goal_row(goal, _can_manage(ctx))


_FIELDS_HELP = """\
`coins_needed` is in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
`points_needed` is downtime points. `street_position` is a whole number.
Use a building key from describe_mcp allowed_values.buildings (default guild_hall).
`item_needs` is a list of {"item_id", "quantity" (>= 1)}, at most 10 rows.
`item_ref` works only inside propose_bundle.
`planned_rewards` is a list of {"kind": "shop"|"quest"|"downtime"|"location", ...}.
Give each planned reward exactly one of its id (shop_id, quest_id, downtime_action_id,
location_id) or "name". Inside propose_bundle you may give shop_ref, quest_ref or
downtime_action_ref instead. A location has no ref. A planned reward stays hidden and
opens by itself when the goal finishes. A target must not be open now or planned by
another goal.
A goal needs at least one need: coins, points or an item.
Limits: name 120 chars, description 5000 chars, note 2000 chars.
"""


def _with_field_help(fn):
    fn.__doc__ = fn.__doc__.rstrip() + "\n\n" + _FIELDS_HELP
    return fn


@agent_tool(feature="goals")
@_with_field_help
def propose_goal(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str = "",
    building: str | None = None,
    street_position: int | None = None,
    coins_needed: int | None = None,
    points_needed: int | None = None,
    item_needs: list[dict] | None = None,
    planned_rewards: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new club goal. Never creates a goal; a club admin must approve it first.

    A repeat name that is still pending, or a repeat idempotency key, returns that
    proposal with created: false. At most 20 pending goal_create proposals per connection.
    """
    name = check_text_args(
        name=name, description=description, note=note, idempotency_key=idempotency_key
    )
    raw: dict[str, Any] = {"name": name}
    for key, value in (
        ("description", description or None),
        ("building", building),
        ("street_position", to_whole_number(street_position, "street_position")),
        ("coins_needed", to_whole_number(coins_needed, "coins_needed")),
        ("points_needed", to_whole_number(points_needed, "points_needed")),
        ("item_needs", item_needs),
        ("planned_rewards", planned_rewards),
    ):
        if value is not None:
            raw[key] = value
    return submit_proposal(
        ctx,
        mcp_ctx,
        "goal_create",
        "goal",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("name", name),
    )


def _with_field_help(fn):
    fn.__doc__ = fn.__doc__.rstrip() + "\n\n" + _FIELDS_HELP
    return fn


@agent_tool(feature="goals")
@_with_field_help
def propose_goal_update(
    ctx,
    mcp_ctx: Context,
    goal_id: int,
    name: str | None = None,
    description: str | None = None,
    building: str | None = None,
    street_position: int | None = None,
    coins_needed: int | None = None,
    points_needed: int | None = None,
    item_needs: list[dict] | None = None,
    planned_rewards: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a change to one open goal, found by goal_id (see list_goals).

    Give at least one field to change. Nothing changes until a club admin approves.
    `item_needs` and `planned_rewards` replace the whole list when given; omit them
    to keep the list. Needs lock after the first gift. Only an open goal can change.
    A repeat goal_id that is still pending, or a repeat idempotency key, returns that
    proposal with created: false. At most 20 pending goal_update proposals per connection.
    """
    name = check_text_args(
        name=name,
        name_required=False,
        description=description,
        note=note,
        idempotency_key=idempotency_key,
    )
    raw: dict[str, Any] = {"goal_id": goal_id}
    for key, value in (
        ("name", name or None),
        ("description", description),
        ("building", building),
        ("street_position", to_whole_number(street_position, "street_position")),
        ("coins_needed", to_whole_number(coins_needed, "coins_needed")),
        ("points_needed", to_whole_number(points_needed, "points_needed")),
        ("item_needs", item_needs),
        ("planned_rewards", planned_rewards),
    ):
        if value is not None:
            raw[key] = value
    if len(raw) == 1:
        raise ToolError(
            "At least one of name, description, building, street_position, coins_needed, "
            "points_needed, item_needs or planned_rewards must be provided."
        )
    return submit_proposal(
        ctx,
        mcp_ctx,
        "goal_update",
        "goal update",
        raw,
        note,
        idempotency_key,
        _serialize_change,
        dedupe=("goal_id", goal_id),
    )
