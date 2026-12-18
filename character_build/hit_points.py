"""Hit points by level: the rows of each class level and who may choose them.

Level 1 of the first class has no row. It gives the full hit die, unless the
character has a hand-entered max HP number that already holds it.
"""

from dataclasses import dataclass

from player_characters import life
from player_characters.classes import class_rows

from . import build as build_module
from .models import HitPointRule

FIRST = "first"


@dataclass(frozen=True)
class LevelHp:
    """One class level. ``method`` is a ``HitPointLevel.Method``, ``FIRST`` or None."""

    character_class: object
    class_name: str
    class_level: int
    die: int | None
    row: object
    method: str | None
    value: int | None
    pending: bool
    first_level: bool


def fixed_value(die):
    """Return the fixed hit points of a hit die, or None for no die."""
    return None if die is None else die // 2 + 1


def rule_for(club):
    """Return the club rule: ``fixed``, ``roll`` or ``both``."""
    rule = HitPointRule.objects.filter(club=club).first()
    return rule.method if rule else HitPointRule.Method.BOTH.value


def has_hand_number(character, *, build=None):
    """True when max HP is set by hand: no rows, or at least one ``hand`` row."""
    if character.max_hp is None:
        return False
    entries = build_module.hp_entries(character, build=build)
    return not entries or any(r.method == "hand" for r in entries.values())


def levels(character, *, build=None, rows=None):
    """Return a ``LevelHp`` for every class level, class by class.

    ``rows`` are the class rows when the caller has them without a query."""
    entries = build_module.hp_entries(character, build=build)
    hand = has_hand_number(character, build=build)
    result = []
    for class_row in class_rows(character) if rows is None else rows:
        option = class_row.character_class
        die = option.hit_die if option is not None else None
        pk = option.pk if option is not None else None
        for level in range(1, (class_row.level or 1) + 1):
            row = entries.get((pk, level)) if option is not None else None
            first = class_row.is_first and level == 1
            pending = False
            if first:
                method = "hand" if hand else FIRST
                value = None if hand else die
            elif row is not None:
                method, value = row.method, row.value
            elif hand and not entries:
                method, value = "hand", None
            elif die is None:
                method, value = None, None
            else:
                method, value, pending = None, None, True
            result.append(
                LevelHp(option, class_row.name, level, die, row, method, value, pending, first)
            )
    return result


def pending_levels(character, *, build=None):
    """Return the levels that still need hit points."""
    return [lv for lv in levels(character, build=build) if lv.pending]


def can_choose(membership, character):
    """May this member choose hit points: a GM or club admin, or the owner of a living character."""
    if membership is None or membership.club_id != character.club_id:
        return False
    if membership.is_game_master or membership.is_club_admin:
        return True
    return character.owner_id == membership.pk and life.can_act(character)


def can_correct(membership, character):
    """May this member correct hit points: a GM or club admin of the club."""
    if membership is None or membership.club_id != character.club_id:
        return False
    return bool(membership.is_game_master or membership.is_club_admin)
