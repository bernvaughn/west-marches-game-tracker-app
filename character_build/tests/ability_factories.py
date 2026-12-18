"""Plain helpers for ability score tests. Not pytest fixtures."""

from accounts.models import Membership
from character_build import ability_scores
from character_build.models import AbilityRoll, ClubAbilityRules

DEFAULT_TOTALS = (15, 14, 12, 11, 10, 8)
KEYS = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")


def ability_rules(club, **fields):
    """Create or update the club's ability rules."""
    rules, _ = ClubAbilityRules.objects.update_or_create(club=club, defaults=fields)
    return rules


def owner_of(character):
    return Membership.objects.get(pk=character.owner_id)


def rolled(character, *, totals=DEFAULT_TOTALS, by=None, note=""):
    """Create a roll with these totals."""
    return AbilityRoll.objects.create(
        character=character,
        formula="4d6kh3",
        results=[{"dice": [t, 1, 1, 1], "kept": [t], "total": t} for t in totals],
        totals=list(totals),
        note=note,
        by=by,
    )


def assigned(character, *, method="array", scores=None, by=None):
    """Assign scores through the service. The array in order by default."""
    scores = scores or dict(zip(KEYS, (15, 14, 13, 12, 10, 8), strict=True))
    return ability_scores.assign(character, method, scores, by=by or owner_of(character))
