"""Context for the choices notice on the character sheet."""

from django.urls import reverse

from . import choices
from .build import load_build, pending_choices


def context(request, character):
    """Return the template context for _panel_choices.html, or None to render nothing."""
    if request is None or not choices.can_make_pick(request.user, character):
        return None
    count = len(pending_choices(character, build=load_build(character)))
    if not count:
        return None
    url = reverse(
        "character_build:choices",
        kwargs={"club_slug": character.club.slug, "pk": character.pk},
    )
    return {"count": count, "url": url}
