"""Start a play copy, with a cap of five new copies per character in 24 hours."""

from datetime import timedelta

from django.db import transaction
from django.utils import dateformat, timezone

from play_sessions.core import to_club_local
from player_characters.models import Character

from .models import PlayCopy
from .state import full_state
from .tracker import snapshot, tracker_for

CAP = 5
WINDOW = timedelta(hours=24)


class CapReached(Exception):
    """The character already started the capped number of copies in the window."""

    def __init__(self, next_at):
        super().__init__(next_at)
        self.next_at = next_at


def next_from(times_newest_first):
    """Return when the next start is allowed, or None. Times are inside the window."""
    if len(times_newest_first) < CAP:
        return None
    return times_newest_first[CAP - 1] + WINDOW


def next_allowed(character, *, now=None):
    """Return the time the next copy may start, or None. Deleted copies count."""
    now = now or timezone.now()
    times = list(
        PlayCopy.objects.filter(character=character, started_at__gt=now - WINDOW)
        .order_by("-started_at", "-id")
        .values_list("started_at", flat=True)[:CAP]
    )
    return next_from(times)


def start_play_copy(character, *, by, now=None):
    """Lock in today's tracker as a new play copy at full. Raise CapReached at the cap."""
    now = now or timezone.now()
    with transaction.atomic():
        Character.objects.select_for_update().filter(pk=character.pk).values_list(
            "pk", flat=True
        ).get()
        next_at = next_allowed(character, now=now)
        if next_at is not None:
            raise CapReached(next_at)
        snap = snapshot(tracker_for(character))
        return PlayCopy.objects.create(
            character=character,
            snapshot=snap,
            state=full_state(snap),
            started_by=by,
            started_at=now,
        )


def local_text(club, dt):
    """Format a time in the club's local zone, like "19 Dec 2026, 14:05"."""
    return dateformat.format(to_club_local(club, dt), "j M Y, H:i")
