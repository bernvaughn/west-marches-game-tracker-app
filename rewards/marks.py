"""Writes for the player's "nothing to record" marks and the outside prompt."""

from .models import OutsideRewardsDismissal, RewardMark


def mark_nothing(character, session, rewards, user):
    """Mark each reward as needing no record. Return how many marks were new."""
    created = 0
    for reward in rewards:
        _, new = RewardMark.objects.get_or_create(
            character=character, session=session, reward=reward, defaults={"created_by": user}
        )
        created += new
    return created


def dismiss_outside(character, user):
    """Hide the "items earned before the app" prompt. Keep the first date."""
    dismissal, _ = OutsideRewardsDismissal.objects.get_or_create(
        character=character, defaults={"dismissed_by": user}
    )
    return dismissal
