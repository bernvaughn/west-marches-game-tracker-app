"""Inbox source protocol and data structures for the review inbox.

This module defines the InboxItem dataclass and InboxSource protocol that
sources must implement to integrate with the review inbox. Sources should
re-check 'still waiting' under `select_for_update`, reuse the existing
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

The InboxSource protocol requires:
- key: str - identifier of the source
- label: str - display label for the source
- visible(request, self) -> bool - whether the source is visible to the requester
- items(request, self) -> List[InboxItem] - items in the source
- preview(request, self, item_key) -> str - HTML preview of the item
- decide(request, self, item_key, action, reason) -> str - decision text

ACTIONS = ("approve", "reject")
ALREADY_DECIDED = "Someone already decided this one."
NOT_FOUND = "This item does not exist."
OPEN_PAGE = "This one needs more than yes or no. Press o to open its page."

InboxDecisionError is raised for "already decided", "not found" and refusals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Protocol, runtime_checkable, ListType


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


@runtime_checkable
class InboxSource(Protocol):
    key: str
    label: str
    visible(request, self) -> bool
    items(request, self) -> List[InboxItem]
    preview(request, self, item_key) -> str
    decide(request, self, item_key, action, reason) -> str


class InboxDecisionError(Exception):
    """Exception raised when a decision cannot be made."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class InboxSourceRegistry:
    """Registry of inbox sources."""

    def __init__(self):
        self._sources: dict[str, InboxSource] = {}
        self._source_order: List[str] = []

    def register(self, source: InboxSource) -> InboxSource:
        """Register a source. Idempotent - registering the same key again is a no-op."""
        if source.key in self._sources:
            return self._sources[source.key]
        self._sources[source.key] = source
        self._source_order.append(source.key)
        return source

    def unregister(self, key: str) -> None:
        """Unregister a source by key (for test fixtures)."""
        if key in self._sources:
            del self._sources[key]
            self._source_order = [k for k in self._source_order if k != key]

    def sources_for(self, request) -> List[InboxSource]:
        """Return visible sources in registration order."""
        return [source for source in self._sources.values() if source.visible(request, None)]

    def source_for(self, request, key: str) -> InboxSource | None:
        """Return source by key or None if missing or not visible."""
        source = self._sources.get(key)
        if source and source.visible(request, None):
            return source
        return None


# Global registry instance
_sources_registry = InboxSourceRegistry()


def register_source(source: InboxSource) -> InboxSource:
    """Register a source with the global registry."""
    return _sources_registry.register(source)


def unregister_source(key: str) -> None:
    """Unregister a source by key."""
    _sources_registry.unregister(key)


def sources_for(request) -> List[InboxSource]:
    """Return visible sources in registration order."""
    return _sources_registry.sources_for(request)


def source_for(request, key: str) -> InboxSource | None:
    """Return source by key or None if missing or not visible."""
    return _sources_registry.source_for(request, key)