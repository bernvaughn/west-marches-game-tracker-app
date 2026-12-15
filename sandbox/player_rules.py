"""Demo-only rules for a visitor's character."""

from downtime.services import award
from player_characters.models import Character

DEMO_STARTING_POINTS = 3


def existing_character(club, membership):
    """Return the visitor's first character in the club, or None."""
    if membership is None:
        return None
    return Character.objects.filter(club=club, owner=membership).order_by("pk").first()


def grant_starting_points(character, by):
    """Give a new demo character a few downtime points to try downtime."""
    award(character, DEMO_STARTING_POINTS, note="Demo starting points", by=by, club=character.club)
