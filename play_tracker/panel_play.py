"""The Play section of the character sheet. It adds one query: recent copies."""

from django.db.models import Q
from django.utils import timezone

from accounts.permissions import can_view_inventory
from player_characters import life

from .models import PlayCopy
from .start import CAP, WINDOW, local_text, next_from

SHOWN = 5


def visible(request, character):
    user = getattr(request, "user", None)
    return user is not None and can_view_inventory(user, character)


def context(request, character):
    since = timezone.now() - WINDOW
    # Rows in the window sort before older ones, so the first CAP of them are all here.
    rows = list(
        PlayCopy.objects.filter(character=character)
        .filter(Q(deleted_at__isnull=True) | Q(started_at__gt=since))
        .order_by("-started_at", "-id")[: SHOWN + CAP]
    )
    copies = [r for r in rows if r.deleted_at is None][:SHOWN]
    next_at = next_from([r.started_at for r in rows if r.started_at > since])
    return {
        "character": character,
        "can_start": life.can_act(character),
        "copies": copies,
        "newest": copies[0] if copies else None,
        "next_allowed": next_at,
        "next_allowed_text": local_text(character.club, next_at) if next_at else "",
    }
