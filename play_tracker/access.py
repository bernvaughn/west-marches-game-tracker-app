"""Who may see and track a play copy. Other players get a 404."""

from django.http import Http404

from accounts.permissions import can_view_inventory
from player_characters import life

from .models import PlayCopy


def can_view(user, play_copy):
    return play_copy.deleted_at is None and can_view_inventory(user, play_copy.character)


def can_track(user, play_copy):
    return can_view(user, play_copy) and life.can_act(play_copy.character)


def get_copy_or_404(request, pk):
    """Return the live copy of this club, or raise 404 when the user may not view it."""
    found = (
        PlayCopy.objects.for_club(request.club)
        .live()
        .select_related("character", "character__club")
        .filter(pk=pk)
        .first()
    )
    if found is None or not can_view(request.user, found):
        raise Http404
    return found
