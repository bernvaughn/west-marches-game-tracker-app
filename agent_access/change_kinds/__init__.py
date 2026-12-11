"""Change kind registry.

Kinds are registered at import time. Tests can monkeypatch `_KINDS` to add fake kinds.
"""

from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotApplicable,
    ChangeNotUndoable,
    DiffRow,
)

_KINDS: dict[str, ChangeKind] = {}


def register(kind: ChangeKind) -> None:
    """Register a change kind. Raises if key already exists."""
    if kind.key in _KINDS:
        raise ChangeInvalid(f"Duplicate change kind: {kind.key}")
    _KINDS[kind.key] = kind


def get(key: str) -> ChangeKind:
    """Get a change kind by key. Raises ChangeInvalid if unknown."""
    try:
        return _KINDS[key]
    except KeyError as exc:
        raise ChangeInvalid(f"Unknown change kind: {key}") from exc


def all_kinds() -> list[ChangeKind]:
    """Return all registered kinds."""
    return list(_KINDS.values())


# Import shop_create to register it
# Import downtime action kinds to register them
# Import item kinds to register them
# Import quest kinds to register them
# Import starting equipment kinds to register them
from . import (  # noqa: E402
    bundle,  # noqa: F401
    downtime_action_create,  # noqa: F401
    downtime_action_retire,  # noqa: F401
    downtime_action_update,  # noqa: F401
    feature_request,  # noqa: F401
    item_create,  # noqa: F401
    item_retire,  # noqa: F401
    item_update,  # noqa: F401
    quest_create,  # noqa: F401
    quest_retire,  # noqa: F401
    quest_update,  # noqa: F401
    rotation_create,  # noqa: F401
    rotation_retire,  # noqa: F401
    rotation_update,  # noqa: F401
    shop_create,  # noqa: F401
    shop_stock_update,  # noqa: F401
    starting_background_entry,  # noqa: F401
    starting_background_entry_remove,  # noqa: F401
    starting_class_entry,  # noqa: F401
    starting_class_entry_remove,  # noqa: F401
    starting_level_grant,  # noqa: F401
    starting_level_remove,  # noqa: F401
    starting_magic_entitlement,  # noqa: F401
    starting_magic_remove,  # noqa: F401
)

# Re-export for convenience
__all__ = [
    "ChangeInvalid",
    "ChangeKind",
    "ChangeNotApplicable",
    "ChangeNotUndoable",
    "DiffRow",
    "register",
    "get",
    "all_kinds",
]
