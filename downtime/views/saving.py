"""Save for this and Stop saving."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required
from core.redirects import safe_next_url
from downtime import saving, services
from downtime.models import DowntimeAction
from player_characters.selection import selected_character


def _back(request, club_slug):
    target = safe_next_url(request, request.POST.get("next"))
    return redirect(target or reverse("downtime:play", args=[club_slug]))


@club_member_required
@require_POST
def saving_set(request, club_slug, pk):
    action = get_object_or_404(DowntimeAction, pk=pk, club=request.club)
    character = selected_character(request)
    if character is None:
        messages.error(request, "You have no character to save with.")
    else:
        try:
            saving.set_goal(character, action)
        except services.DowntimeError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"Saving for {action.name}.")
    return _back(request, club_slug)


@club_member_required
@require_POST
def saving_stop(request, club_slug):
    character = selected_character(request)
    if character is not None:
        saving.stop(character)
    messages.success(request, "Stopped saving.")
    return _back(request, club_slug)


saving_urls = [
    path("saving/save/<int:pk>/", saving_set, name="saving_set"),
    path("saving/stop/", saving_stop, name="saving_stop"),
]
