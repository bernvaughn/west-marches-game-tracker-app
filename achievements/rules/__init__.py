"""Rule registry. A module in this package registers its rules at import time."""

import importlib
import operator
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass

from django.utils import timezone

GROUPS = (
    ("sessions", "Sessions"),
    ("quests", "Quests"),
    ("exploration", "Exploration"),
    ("items", "Items"),
    ("shops", "Shops"),
    ("downtime", "Downtime"),
    ("goals", "Club goals"),
    ("levels", "Level"),
)
# The club feature that must be on before a group shows a "Next" row.
GROUP_FEATURES = {
    "sessions": "sessions",
    "quests": "quests",
    "exploration": "map",
    "shops": "shops",
    "downtime": "downtime",
    "goals": "goals",
}
_GROUP_INDEX = {key: i for i, (key, _label) in enumerate(GROUPS)}

_RULES = {}
_loaded = False


@dataclass(frozen=True)
class Rule:
    """A rule returns the date a character earned it, or None.

    ``triggers`` is a tuple of ``(model_label, path)``. ``path`` is a dotted attribute
    path from a saved instance to its character. An empty path means the instance is
    the character.

    ``progress`` is optional. It takes a character and returns ``(have, need)``, or None.
    """

    key: str
    title: str
    description: str
    group: str
    order: int
    earned_on: Callable
    triggers: tuple = ()
    progress: Callable | None = None


def register(rule):
    if rule.key in _RULES:
        raise ValueError(f"Achievement rule {rule.key!r} is already registered.")
    _RULES[rule.key] = rule
    return rule


def load_rules():
    global _loaded
    if _loaded:
        return
    _loaded = True
    for module in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{module.name}")


def all_rules():
    load_rules()
    return sorted(
        _RULES.values(),
        key=lambda r: (_GROUP_INDEX.get(r.group, len(GROUPS)), r.order, r.key),
    )


def get_rule(key):
    load_rules()
    return _RULES.get(key)


def club_today(club):
    from play_sessions.core import to_club_local

    return to_club_local(club, timezone.now()).date()


def count_rule(rows, count, to_date, *, order_by=()):
    """Return ``(earned_on, progress)`` for "has at least ``count`` rows".

    ``rows(character)`` returns a queryset. ``order_by`` sorts it for the earned date;
    an empty tuple keeps the queryset's own order. ``to_date(character, row)`` turns the
    Nth row into the earned date.
    """

    def earned_on(character):
        query = rows(character)
        if order_by:
            query = query.order_by(*order_by)
        found = list(query[count - 1 : count])
        return to_date(character, found[0]) if found else None

    def progress(character):
        return rows(character).count(), count

    return earned_on, progress


def local_date(attr):
    """A ``to_date`` that reads a dotted datetime attribute as a club-local date."""
    getter = operator.attrgetter(attr)

    def to_date(character, row):
        from play_sessions.core import to_club_local

        return to_club_local(character.club, getter(row)).date()

    return to_date
