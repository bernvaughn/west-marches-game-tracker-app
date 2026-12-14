"""Base classes for the change kind registry."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple


class DiffRow(NamedTuple):
    """A single row in a before/after diff."""

    label: str
    before: str
    after: str


@dataclass(frozen=True)
class ChangeKind:
    """A registered kind of proposed change."""

    key: str
    label: str
    validate: Callable[[Any, dict], dict]
    snapshot: Callable[[Any, dict], dict]
    apply: Callable[[Any, Any], Any]
    undo: Callable[[Any, Any], None]
    diff: Callable[[Any], list[DiffRow]]
    feature: str | None = None
    """Feature key this kind belongs to, or None when the kind is always on.

    When the named feature is off for a club, proposals of this kind are
    refused and the kind stays pending ("feature off"). Always-on kinds
    (item_*, feature_request, bundle) leave this unset.
    """
    club_admin_only: bool = False
    """True when only a club admin's connection may propose this kind."""


class ChangeInvalid(Exception):
    """Raised when validation fails."""

    def __init__(self, message: str, errors: dict | None = None):
        self.errors = errors or {}
        super().__init__(message)


class ChangeNotApplicable(Exception):
    """Raised when a change cannot be applied (wrong status, etc.)."""

    pass


class ChangeNotUndoable(Exception):
    """Raised when a change cannot be undone."""

    pass


def fmt_value(value) -> str:
    """Format a value for a diff cell: None/empty -> '—', else string."""
    if value is None or value == "":
        return "—"
    return str(value)


def validate_name(name, *, max_len=200, field_name="name") -> str:
    """Validate a name: required, stripped, at most max_len characters."""
    name = (name or "").strip()
    if not name:
        msg = f"{field_name.capitalize()} is required."
        raise ChangeInvalid(msg, errors={field_name: msg})
    if len(name) > max_len:
        msg = f"{field_name.capitalize()} exceeds {max_len} characters"
        raise ChangeInvalid(msg, errors={field_name: msg})
    return name
