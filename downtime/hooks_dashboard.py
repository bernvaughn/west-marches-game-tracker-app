"""Dashboard card for the downtime action a character saves for (U1257, U1258)."""

from django.urls import reverse

from accounts.dashboard_providers import BaseDashboardProvider, register_provider
from accounts.features import feature_enabled
from downtime import saving, services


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
            return {"state": None, "refresh_url": refresh_url}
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
            "play_url": reverse("downtime:play", args=[club.slug]),
            "start_url": start_url,
            "start_modal": start_modal,
        }


def register():
    register_provider(SavingDashboardProvider())
