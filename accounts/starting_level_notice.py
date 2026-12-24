"""Decide whether a club's characters have outgrown its starting level."""

import statistics


def notice_state(club):
    """Return the typical level when most active characters are above the starting level."""
    from player_characters.models import Character

    levels = list(
        Character.objects.filter(club=club)
        .not_archived()
        .living()
        .present()
        .filter(level__isnull=False)
        .values_list("level", flat=True)
    )
    above = sum(1 for level in levels if level > club.starting_level)
    if not levels or above * 2 <= len(levels):
        return None
    return {"typical": statistics.median_low(levels), "above": above, "total": len(levels)}
