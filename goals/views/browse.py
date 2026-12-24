"""Browse pages (slice S1): the goals list and a goal's page."""

from django.shortcuts import render

from accounts.permissions import (
    can_see_gm_details,
    club_member_required,
    is_club_admin,
    is_game_master,
)
from accounts.scoping import club_get_object_or_404

from ..models import ClubGoal
from ..progress import goal_helpers, goal_needs, goal_percent, need_rows
from .give import give_context
from .rewards import reward_context


def _can_manage(request):
    return is_club_admin(request.user, request.club) or is_game_master(request.user, request.club)


@club_member_required
def index(request, club_slug):
    goals = ClubGoal.objects.for_club(request.club)
    open_goals = list(goals.filter(status=ClubGoal.Status.OPEN).order_by("-created", "-id"))
    for goal in open_goals:
        goal.percent = goal_percent(goal)
    finished = goals.filter(status=ClubGoal.Status.FINISHED).order_by("-finished_at", "-id")
    closed = goals.filter(status=ClubGoal.Status.CLOSED).order_by("-closed_at", "-id")
    context = {
        "open_goals": open_goals,
        "finished_goals": list(finished),
        "closed_goals": list(closed),
        "can_manage": _can_manage(request),
        "show_starter": can_see_gm_details(request.user, request.club),
    }
    return render(request, "goals/index.html", context)


@club_member_required
def detail(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    needs = goal_needs(goal)
    percent = goal_percent(goal, needs)
    helpers = goal_helpers(goal)
    is_open = goal.status == ClubGoal.Status.OPEN
    context = {
        "goal": goal,
        "needs": need_rows(needs),
        "percent": percent,
        "helpers": helpers,
        "helped_title": f"Who helped ({len(helpers)})",
        "badge_text": f"{percent}% built",
        "art": "building_site" if is_open else goal.building,
        "is_open": is_open,
        "can_manage": _can_manage(request),
        **give_context(request, goal),
        **reward_context(request, goal),
    }
    return render(request, "goals/detail.html", context)
