"""Plan room checks for agent changes that add catalogue or town rows."""

from collections import Counter

from django.contrib import messages
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html

from accounts.plan_limits import LimitReached, can_add

from ..change_kinds.base import ChangeInvalid

CREATE_RESOURCE = {
    "item_create": "items",
    "shop_create": "town",
    "quest_create": "town",
    "downtime_action_create": "town",
}


class PlanLimitRefused(ChangeInvalid):
    """The club has no room on its plan. The proposal stays pending."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def require_agent_room(club, kinds) -> None:
    """Raise PlanLimitRefused when creating one row per create kind would pass a limit."""
    counts = Counter(CREATE_RESOURCE[k] for k in kinds if k in CREATE_RESOURCE)
    for resource, n in counts.items():
        check = can_add(club, resource, n)
        if not check.ok:
            raise PlanLimitRefused(check.message)


def refused_from(exc: LimitReached) -> PlanLimitRefused:
    return PlanLimitRefused(exc.message)


def flash_limit(request, message: str) -> None:
    try:
        url = reverse("plans")
    except NoReverseMatch:
        url = "/plans/"
    messages.warning(request, format_html('{} <a href="{}">See the plans</a>', message, url))
