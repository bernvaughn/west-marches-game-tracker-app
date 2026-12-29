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
    game_master_kind: bool = False
    pending_clash: Callable[[Any, dict, set], dict[str, str]] | None = None
    """Optional check against other pending proposals.

    Called as `(club, cleaned, exclude_ids)` after `validate`. Returns a map of
    field to message. An empty dict means no clash. Propose, validate and
    update_pending call it. Approve and admin edit do not.
    """
    warnings: Callable[[Any], list[str]] | None = None
    """Optional review-page warnings for a change. Returns a list of messages."""


class ChangeInvalid(Exception):
    """Raised when validation fails."""

    def __init__(self, message: str, errors: dict | None = None):
        self.errors = errors or {}
        super().__init__(message)


class ChangeNotApplicable(Exception):
    """Raised when a change cannot be applied (wrong status, etc.)."""

    pass


class ChangeStale(ChangeNotApplicable):
    """Raised when a proposal changed after it was shown to the approver."""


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


def is_whole(value) -> bool:
    """Return True for an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def yes_no(value) -> str:
    """Return "Yes" or "No" for a truthy or falsy value."""
    return "Yes" if value else "No"


def fail(errors):
    """Raise ChangeInvalid with the first message and the whole errors dict."""
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _unknown_message(raw, allowed) -> str | None:
    unknown = set(raw) - set(allowed)
    return f"Unknown fields: {', '.join(sorted(unknown))}" if unknown else None


def note_unknown(raw, allowed, errors) -> None:
    """Set errors["unknown"] when raw has keys outside allowed."""
    message = _unknown_message(raw, allowed)
    if message:
        errors["unknown"] = message


def reject_unknown(raw, allowed) -> None:
    """Raise ChangeInvalid when raw has keys outside allowed."""
    message = _unknown_message(raw, allowed)
    if message:
        raise ChangeInvalid(message)
