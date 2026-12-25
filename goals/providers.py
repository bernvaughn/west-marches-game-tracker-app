"""Club goal dashboard card (U584)."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import BaseDashboardProvider, register_provider
from core.request_memo import memo

from .models import ClubGoal
from .progress import built_share, goal_helpers, goal_needs, goal_needs_many, goal_percent
from .rewards import opened_rewards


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


FINISHED_CARD_DAYS = 3


def recently_finished_goal(club):
    """The goal finished most recently within the last few days, or None."""

    def compute():
        since = timezone.now() - timedelta(days=FINISHED_CARD_DAYS)
        goals = ClubGoal.objects.for_club(club).filter(
            status=ClubGoal.Status.FINISHED, finished_at__gte=since
        )
        return goals.order_by("-finished_at", "-id").first()

    return memo(("recently_finished_goal", club.pk), compute)


def helper_share(helper, needs) -> float:
    """Percent of the goal this helper built, with the same weights as `goal_percent`."""

    def amount_of(need):
        if need.kind == "coins":
            return helper.coins
        if need.kind == "points":
            return helper.points
        return sum(q for item, q in helper.items if item.pk == need.item.pk)

    built, total = built_share(needs, amount_of)
    return built / total * 100 if total else 0.0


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
        return nearest_open_goal(club) is not None or recently_finished_goal(club) is not None

    def get_context(self, request, club, character, membership):
        nearest = nearest_open_goal(club)
        if nearest is None:
            goal = recently_finished_goal(club)
            needs, percent = goal_needs(goal), 100
        else:
            goal, needs, percent = nearest
        rows = [(h, helper_share(h, needs)) for h in goal_helpers(goal)]
        ranked = sorted(rows, key=lambda row: -row[1])
        own_text = None
        if character is not None:
            for helper, share in rows:
                if helper.character.pk == character.pk:
                    own_text = share_text(share)
        detail_url = reverse("goals:detail", args=[club.slug, goal.pk])
        finished = nearest is None
        return {
            "finished": finished,
            "finished_at": goal.finished_at,
            "opened": opened_rewards(goal) if finished else [],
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
