"""Rewards page (slice S4): the GM picks what a finished goal opens."""

from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import admin_or_gm_required, is_club_admin, is_game_master
from accounts.scoping import club_get_object_or_404

from ..models import ClubGoal
from ..rewards import RewardError, open_rewards, opened_rewards, waiting_rewards


@admin_or_gm_required
@require_POST
def rewards(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    try:
        made = open_rewards(
            goal, request.POST.getlist("pick"), request.user, today=timezone.localdate()
        )
    except RewardError as exc:
        messages.error(request, str(exc))
    else:
        noun = "reward" if len(made) == 1 else "rewards"
        messages.success(request, f"Opened {len(made)} {noun} for the whole club.")
    return redirect("goals:detail", club_slug, goal.pk)


def reward_context(request, goal) -> dict:
    """Context for the reward card on the goal page."""
    can_pick = goal.status == ClubGoal.Status.FINISHED and (
        is_club_admin(request.user, goal.club) or is_game_master(request.user, goal.club)
    )
    return {
        "reward_opened": opened_rewards(goal),
        "reward_can_pick": can_pick,
        "reward_waiting": waiting_rewards(goal.club, timezone.localdate()) if can_pick else [],
        "reward_url": reverse("goals:rewards", args=[goal.club.slug, goal.pk]),
    }
