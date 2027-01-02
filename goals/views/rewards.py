"""Rewards page (slice S4): the GM picks what a finished goal opens."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.features import feature_enabled
from accounts.permissions import (
    admin_or_gm_required,
    club_admin_required,
    is_club_admin,
    is_game_master,
)
from accounts.scoping import club_get_object_or_404
from downtime.views.actions import GoalHold, new_action_for_goal
from play_sessions.core import club_today

from ..models import ClubGoal
from ..rewards import (
    RewardError,
    can_make_action,
    live_action_picks,
    open_rewards,
    opened_rewards,
    plan_new_action,
    plannable_rewards,
    planned_rewards,
    waiting_rewards,
)
from ..rewards import plan_rewards as plan
from ..rewards import unplan_reward as unplan


@admin_or_gm_required
@require_POST
def rewards(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    try:
        made = open_rewards(
            goal, request.POST.getlist("pick"), request.user, today=club_today(request.club)
        )
    except RewardError as exc:
        messages.error(request, str(exc))
    else:
        noun = "reward" if len(made) == 1 else "rewards"
        messages.success(request, f"Opened {len(made)} {noun} for the whole club.")
    return redirect("goals:detail", club_slug, goal.pk)


@admin_or_gm_required
@require_POST
def plan_rewards(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    today = club_today(request.club)
    picks = request.POST.getlist("pick")
    if request.POST.get("confirm") != "1":
        live = live_action_picks(goal, picks, today)
        if live:
            context = {"goal": goal, "live": live, "picks": picks}
            return render(request, "goals/plan_confirm.html", context)
    try:
        made = plan(goal, picks, request.user, today=today)
    except RewardError as exc:
        messages.error(request, str(exc))
    else:
        noun = "reward" if len(made) == 1 else "rewards"
        messages.success(request, f"Planned {len(made)} {noun}. They open when the goal finishes.")
    return redirect("goals:detail", club_slug, goal.pk)


@club_admin_required
def new_reward_action(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    if not feature_enabled(goal.club, "downtime"):
        raise Http404
    detail = reverse("goals:detail", args=[goal.club.slug, goal.pk])
    if goal.status != ClubGoal.Status.OPEN:
        messages.error(request, "Only an open goal can plan rewards.")
        return redirect(detail)
    hold = GoalHold(
        goal_name=goal.name,
        return_url=detail,
        after_save=lambda action: plan_new_action(goal, action, request.user),
    )
    try:
        return new_action_for_goal(request, hold)
    except RewardError as exc:
        messages.error(request, str(exc))
        return redirect(detail)


@admin_or_gm_required
@require_POST
def unplan_reward(request, club_slug, goal_id, reward_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    try:
        unplan(goal, reward_id)
    except RewardError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Removed the planned reward.")
    return redirect("goals:detail", club_slug, goal.pk)


def reward_context(request, goal) -> dict:
    """Context for the reward card on the goal page."""
    is_gm = is_club_admin(request.user, goal.club) or is_game_master(request.user, goal.club)
    can_pick = goal.status == ClubGoal.Status.FINISHED and is_gm
    can_plan = goal.status == ClubGoal.Status.OPEN and is_gm
    can_unplan = goal.status in (ClubGoal.Status.OPEN, ClubGoal.Status.CLOSED) and is_gm
    today = club_today(goal.club)
    return {
        "reward_planned": planned_rewards(goal) if can_unplan else [],
        "reward_plannable": plannable_rewards(goal, today) if can_plan else [],
        "reward_can_plan": can_plan,
        "reward_can_make_action": can_make_action(request.user, goal),
        "reward_new_action_url": reverse("goals:new_reward_action", args=[goal.club.slug, goal.pk]),
        "reward_can_unplan": can_unplan,
        "reward_plan_url": reverse("goals:plan_rewards", args=[goal.club.slug, goal.pk]),
        "reward_opened": opened_rewards(goal),
        "reward_can_pick": can_pick,
        "reward_waiting": waiting_rewards(goal.club, today) if can_pick else [],
        "reward_url": reverse("goals:rewards", args=[goal.club.slug, goal.pk]),
    }
