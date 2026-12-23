"""Starting downtime points for a new character."""

from django.db import transaction

from accounts.features import feature_enabled
from downtime.models import DowntimePointEntry
from downtime.services import award
from player_characters.models import Character
from sandbox.conf import demo_mode

from .models import DEFAULT_NEW_CHARACTER_POINTS, SessionSettings


def new_character_points_for(club):
    settings = SessionSettings.objects.filter(club=club).first()
    return settings.new_character_points if settings else DEFAULT_NEW_CHARACTER_POINTS


def grant_new_character_points(character, by):
    """Give a new character the club's starting points, once. Return the entry or None."""
    club = character.club
    if demo_mode() or not feature_enabled(club, "downtime"):
        return None
    points = new_character_points_for(club)
    if not points:
        return None
    source = f"new_character:{character.pk}"
    with transaction.atomic():
        Character.objects.select_for_update().get(pk=character.pk)
        if DowntimePointEntry.objects.filter(character=character, source=source).exists():
            return None
        entries = award(
            character,
            points,
            note="Starting downtime points",
            by=by,
            source=source,
            club=club,
        )
    return entries[0]
