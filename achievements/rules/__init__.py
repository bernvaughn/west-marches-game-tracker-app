"""Rule registry. A module in this package registers its rules at import time."""

import importlib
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
    ("levels", "Level"),
)
_GROUP_INDEX = {key: i for i, (key, _label) in enumerate(GROUPS)}

_RULES = {}
_loaded = False


@dataclass(frozen=True)
class Rule:
    """A rule returns the date a character earned it, or None.

    ``triggers`` is a tuple of ``(model_label, path)``. ``path`` is a dotted attribute
    path from a saved instance to its character. An empty path means the instance is
    the character.
    """

    key: str
    title: str
    description: str
    group: str
    order: int
    earned_on: Callable
    triggers: tuple = ()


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
