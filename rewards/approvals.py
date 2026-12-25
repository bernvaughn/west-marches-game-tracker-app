"""Approval provider: reward requests the viewer answers."""

from django.urls import reverse

from .hooks_inbox import KEY, _can_see_any, visible_requests


def pending_reward_requests(request):
    if not _can_see_any(request):
        return None
    count = visible_requests(request).count()
    url = ""
    if count:
        url = reverse("accounts:review_inbox", args=[request.club.slug]) + f"?source={KEY}"
    return ("Reward requests", count, url)
