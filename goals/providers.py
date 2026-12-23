"""Club goal dashboard card (U584)."""

from django.urls import reverse

from accounts.dashboard_providers import BaseDashboardProvider, register_provider
from core.request_memo import memo

from .models import ClubGoal
from .progress import goal_helpers, goal_needs_many, goal_percent


def nearest_open_goal(club):
    """Return (goal, needs, percent) for the open goal nearest to done, or None.

    Goals run newest first and `max` keeps the first of equals, so a tie goes to the newest.
    """

    def compute():
        goals = ClubGoal.objects.for_club(club).filter(status=ClubGoal.Status.OPEN)
        ordered = list(goals.order_by("-created", "-id"))
        all_needs = goal_needs_many(ordered)
        rows = []
        for goal in ordered:
            needs = all_needs[goal.pk]
            rows.append((goal, needs, goal_percent(goal, needs)))
        return max(rows, key=lambda row: row[2]) if rows else None

    return memo(("nearest_open_goal", club.pk), compute)


def helper_share(helper, needs) -> float:
    """Percent of the goal this helper built, with the same formula as `goal_percent`."""
    if not needs:
        return 0.0
    total = 0.0
    for need in needs:
        if need.kind == "coins":
            part = helper.coins
        elif need.kind == "points":
            part = helper.points
        else:
            part = sum(q for item, q in helper.items if item.pk == need.item.pk)
        total += min(1.0, part / need.needed)
    return total / len(needs) * 100


def share_text(share) -> str:
    if share <= 0:
        return "0%"
    if share < 1:
        return "under 1%"
    return f"{int(share)}%"


class GoalDashboardProvider(BaseDashboardProvider):
    """Dashboard card showing the open club goal nearest to done."""

    key = "goal"
    order = 11
    template = "goals/_dashboard_goal.html"

    def should_show(self, request, club, character, membership):
        return nearest_open_goal(club) is not None

    def get_context(self, request, club, character, membership):
        goal, needs, percent = nearest_open_goal(club)
        rows = [(h, helper_share(h, needs)) for h in goal_helpers(goal)]
        ranked = sorted(rows, key=lambda row: -row[1])
        own_text = None
        if character is not None:
            for helper, share in rows:
                if helper.character.pk == character.pk:
                    own_text = share_text(share)
        detail_url = reverse("goals:detail", args=[club.slug, goal.pk])
        return {
            "goal": goal,
            "percent": percent,
            "top": [{"name": h.character.name, "share_text": share_text(s)} for h, s in ranked[:3]],
            "own_name": character.name if character is not None else None,
            "own_text": own_text,
            "detail_url": detail_url,
            "give_url": detail_url + "#goal-give-title",
        }


def register():
    register_provider(GoalDashboardProvider())
