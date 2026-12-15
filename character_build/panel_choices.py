"""Context for the choices notice on the character sheet and the Downtime page."""

from django.urls import reverse

from . import choices
from .build import load_build


def context(request, character):
    """Return the template context for the choices count, or None to render nothing."""
    if request is None or not choices.can_make_pick(request.user, character):
        return None
    open_slots, waiting = choices.split_pending(character, build=load_build(character))
    if not open_slots and not waiting:
        return None
    url = reverse(
        "character_build:choices",
        kwargs={"club_slug": character.club.slug, "pk": character.pk},
    )
    return {
        "open_count": len(open_slots),
        "waiting_count": len(waiting),
        "url": url,
        "waiting_url": url + "#choices-waiting",
    }
