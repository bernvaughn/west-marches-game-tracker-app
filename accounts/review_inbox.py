"""Inbox source protocol and data structures for the review inbox.

This module defines the InboxItem dataclass and InboxSource protocol that
sources must implement to integrate with the review inbox. Sources should
re-check "still waiting" under `select_for_update`, reuse the existing
decision code, and set quick flags to False when yes or no is not enough.

The InboxItem dataclass is frozen and contains:
- source: str - identifier of the source
- item_key: str - key identifying the item within the source
- title: str - display title
- who: str - who the item is for
- created: datetime - when the item was created
- open_url: str - URL to open the item
- quick_approve: bool - whether a quick approve is valid
- quick_reject: bool - whether a quick reject is valid
- revision: int | None - revision an approve form posts back, or None
- approve_label, reject_label, reason_label: str - button and reason box text
- reason_on_approve: bool - the approve button also sends the reason box

The InboxSource protocol requires:
- key: str - identifier of the source
- label: str - display label for the source
- visible(request) -> bool - whether the source is visible to the requester
- items(request) -> list[InboxItem] - items in the source
- preview(request, item_key) -> str - HTML preview of the item
- decide(request, item_key, action, reason) -> str - decision text

InboxDecisionError is raised for "already decided", "not found" and refusals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

ACTIONS = ("approve", "reject")
ALREADY_DECIDED = "Someone already decided this one."
NOT_FOUND = "This item does not exist."
OPEN_PAGE = "This one needs more than yes or no. Press o to open its page."


@dataclass(frozen=True)
class InboxItem:
    source: str
    item_key: str
    title: str
    who: str
    created: datetime
    open_url: str
    quick_approve: bool = True
    quick_reject: bool = True
    revision: int | None = None
    approve_label: str = "Approve"
    reject_label: str = "Reject"
    reason_label: str = "Reason (optional)"
    reason_on_approve: bool = False


@runtime_checkable
class InboxSource(Protocol):
    key: str
    label: str

    def visible(self, request) -> bool: ...
    def items(self, request) -> list[InboxItem]: ...
    def preview(self, request, item_key) -> str: ...
    def decide(self, request, item_key, action, reason) -> str: ...


class InboxDecisionError(Exception):
    """A source refused a decision. Its text is the toast text."""


_sources: dict[str, InboxSource] = {}


def register(source: InboxSource) -> InboxSource:
    """Register a source. Registering the same object again is a no-op."""
    existing = _sources.get(source.key)
    if existing is not None and existing is not source:
        raise ValueError(f"A different inbox source already uses the key {source.key!r}.")
    _sources[source.key] = source
    return source


def unregister(key: str) -> None:
    """Remove a source by key (for test fixtures)."""
    _sources.pop(key, None)


def sources_for(request) -> list[InboxSource]:
    """Return the sources visible to this request, in registration order."""
    return [s for s in _sources.values() if s.visible(request)]


def source_for(request, key: str) -> InboxSource | None:
    """Return the source with this key, or None if missing or not visible."""
    source = _sources.get(key)
    if source is not None and source.visible(request):
        return source
    return None
