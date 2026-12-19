"""Move a stored Perception bonus into the passive Perception adjustment line.

Passive Perception is worked out from the Perception skill. A bonus that a person typed
by hand and that the worked value lacks becomes an adjustment, so no displayed number moves.
"""

from character_build import adjustments, build, numbers
from character_build.models import NumberAdjustmentChange
from character_options import effects

NOTE = "Perception bonus entered by hand"
TARGET = "passive_perception"


def move_stored_bonus(character):
    """Return the delta written to the passive Perception adjustment, or None.

    None means nothing was moved: the bonus is blank, the worked number is blank, or the
    new adjustment is out of range. 0 means the worked value already matches, or the bonus
    was moved before.
    """
    if character.perception_bonus is None:
        return None
    if NumberAdjustmentChange.objects.filter(
        character=character, target=TARGET, key="", note=NOTE
    ).exists():
        return 0
    state = build.load_build(character, hp=False)
    new = numbers.sheet_number(character, TARGET, build=state).total
    if new is None:
        return None
    old = numbers.hand_rule_total(character, TARGET, 10 + character.perception_bonus, build=state)
    delta = old - new
    if delta == 0:
        return 0
    row = state.adjustments.get((TARGET, ""))
    amount = (row.amount if row is not None else 0) + delta
    if amount == 0:
        adjustments.clear_adjustment(character, TARGET, "", None)
    elif abs(amount) > effects.ADJUSTMENT_MAX:
        return None
    else:
        adjustments.set_adjustment(character, TARGET, "", amount, NOTE, None)
    return delta


def move_all():
    """Move the stored bonus of every character that has one. Return the counts."""
    from player_characters.models import Character

    counts = {"moved": 0, "unchanged": 0, "skipped_blank": 0, "skipped_range": 0}
    characters = (
        Character.objects.filter(perception_bonus__isnull=False)
        .select_related("club")
        .order_by("pk")
    )
    for character in characters:
        delta = move_stored_bonus(character)
        if delta is None:
            state = build.load_build(character, hp=False)
            blank = numbers.sheet_number(character, TARGET, build=state).total is None
            counts["skipped_blank" if blank else "skipped_range"] += 1
        elif delta == 0:
            counts["unchanged"] += 1
        else:
            counts["moved"] += 1
    return counts
