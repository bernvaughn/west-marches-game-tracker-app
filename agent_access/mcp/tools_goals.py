"""Agent tools: read the club's goals (story A119)."""

from typing import Any

from accounts.permissions import is_club_admin, is_game_master
from goals.models import ClubGoal
from goals.progress import goal_needs, goal_percent

from .paging import paginate
from .server import ToolError, agent_tool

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
