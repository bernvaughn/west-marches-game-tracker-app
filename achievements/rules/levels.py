"""Level rules: the character's total level."""

from django.db.models import Q

from play_sessions.core import to_club_local
from player_characters.models import CharacterLevelChange

from . import Rule, club_today, register


def _earned_on(level):
    def earned_on(character):
        if character.level is None or character.level < level:
            return None
        change = (
            CharacterLevelChange.objects.filter(character=character, total_after__gte=level)
            .filter(Q(total_before__isnull=True) | Q(total_before__lt=level))
            .first()
        )
        if change is None:
            return club_today(character.club)
        return to_club_local(character.club, change.at).date()

    return earned_on


def _progress(level):
    def progress(character):
        return character.level or 0, level

    return progress


for _level in (5, 10):
    register(
        Rule(
            key=f"level_{_level}",
            title=f"Level {_level}",
            description=f"Reached level {_level}",
            group="levels",
            order=_level,
            earned_on=_earned_on(_level),
            progress=_progress(_level),
            triggers=(("player_characters.Character", ""),),
        )
    )
