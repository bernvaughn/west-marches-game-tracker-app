"""Dashboard card for the downtime action a character saves for (U1257, U1258)."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from accounts import hints
from accounts.dashboard_providers import BaseDashboardProvider, register_provider
from accounts.features import feature_enabled
from accounts.plan_limits import plan_allows
from downtime import saving, services
from downtime.models import DowntimeAction
from play_sessions.core import club_today
from player_characters import life

POINTS_LINE_KEY = "downtime:points_line"
POINTS_LINE_HIDE = timedelta(days=14)


def _costliest_startable_cost(character, club):
    """Highest cost among live actions the character may start now, or None."""
    if not life.can_act(character):
        return None
    actions = DowntimeAction.objects.filter(club=club).live_on(club_today(club)).with_play_flags()
    adventures_ok = plan_allows(club, "adventures")
    startable = [
        a
        for a in actions
        if (a.has_root_prompt and adventures_ok) or (a.has_plain_entry and not a.has_root_prompt)
    ]
    used = services.starts_this_week(character, startable)
    costs = [
        a.cost
        for a in startable
        if a.per_week_limit is None or used.get(a.pk, 0) < a.per_week_limit
    ]
    return max(costs, default=None)


class SavingDashboardProvider(BaseDashboardProvider):
    """Shows progress toward the saved-for action, or a Start button when ready."""

    key = "saving"
    order = 1
    template = "downtime/_dashboard_saving.html"

    def should_show(self, request, club, character, membership):
        return character is not None and feature_enabled(club, "downtime")

    def get_context(self, request, club, character, membership):
        goal = saving.current_goal(character)
        refresh_url = reverse("accounts:dashboard_partial", args=[club.slug, self.key])
        if goal is None:
            return self._points_line_context(club, character, membership, refresh_url)
        action = goal.action
        balance = services.balance(character)
        left = services.starts_left_this_week(character, action)
        ready = balance >= action.cost and left != 0
        start_modal = not action.is_adventure
        if start_modal:
            start_url = reverse("accounts:dashboard_downtime_spend", args=[club.slug, action.pk])
        else:
            start_url = reverse("downtime:adventure_start", args=[club.slug, action.pk])
        return {
            "state": "ready" if ready else "saving",
            "refresh_url": refresh_url,
            "action": action,
            "have": min(balance, action.cost),
            "cost": action.cost,
            "done_this_week": left == 0,
            "play_url": reverse("downtime:action", args=[club.slug, action.pk]),
            "start_url": start_url,
            "start_modal": start_modal,
        }

    def _points_line_context(self, club, character, membership, refresh_url):
        hidden = {"state": None, "refresh_url": refresh_url}
        cost = _costliest_startable_cost(character, club)
        if cost is None:
            return hidden
        balance = services.balance(character)
        if balance < cost:
            return hidden
        when = hints.dismissed_at(membership, POINTS_LINE_KEY, character)
        if when is not None and timezone.now() - when < POINTS_LINE_HIDE:
            return hidden
        return {
            "state": "points_line",
            "refresh_url": refresh_url,
            "balance": balance,
            "character": character,
            "sort_url": reverse("downtime:play", args=[club.slug]) + "?sort=cost",
        }


def register():
    register_provider(SavingDashboardProvider())
