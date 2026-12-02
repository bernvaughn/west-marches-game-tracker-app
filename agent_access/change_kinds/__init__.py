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
from . import shop_create  # noqa: E402,F401
# Import shop_stock_update to register it
from . import shop_stock_update  # noqa: E402,F401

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
