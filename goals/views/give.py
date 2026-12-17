"""Give action (slice S3): a player gives from a character."""

from django.http import Http404


def give(request, club_slug, goal_id):
    raise Http404("Not built yet")


def give_context(request, goal) -> dict:
    """Context for the give card on the goal page. Slice S3 fills it."""
    return {}
