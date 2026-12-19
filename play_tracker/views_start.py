"""Start a play copy. POST only."""

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import can_view_inventory, club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import life
from player_characters.models import Character

from .start import CapReached, local_text, start_play_copy


@club_member_required
@require_POST
def start(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_view_inventory(request.user, character):
        raise Http404
    if not life.can_act(character):
        raise PermissionDenied
    try:
        copy = start_play_copy(character, by=request.membership)
    except CapReached as capped:
        return render(
            request,
            "play_tracker/start_wait.html",
            {
                "character": character,
                "next_allowed_text": local_text(character.club, capped.next_at),
                "sheet_url": reverse("characters:detail", args=[club_slug, character.pk]),
            },
            status=429,
        )
    return redirect("play_tracker:play_copy", club_slug, copy.pk)
