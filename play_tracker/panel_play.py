"""The Play section of the character sheet. It adds one query: the newest five copies."""

from accounts.permissions import can_view_inventory
from player_characters import life

from .models import PlayCopy

SHOWN = 5


def visible(request, character):
    user = getattr(request, "user", None)
    return user is not None and can_view_inventory(user, character)


def context(request, character):
    copies = list(
        PlayCopy.objects.live().filter(character=character).order_by("-started_at", "-id")[:SHOWN]
    )
    return {
        "character": character,
        "can_start": life.can_act(character),
        "copies": copies,
        "newest": copies[0] if copies else None,
    }
