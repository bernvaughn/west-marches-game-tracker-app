"""Rewards page (slice S4): the GM picks what a finished goal opens."""

from django.http import Http404


def rewards(request, club_slug, goal_id):
    raise Http404("Not built yet")


def reward_context(request, goal) -> dict:
    """Context for the reward card on the goal page. Slice S4 fills it."""
    return {}
