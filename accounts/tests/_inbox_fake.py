"""Fake inbox source for testing the review inbox.

This module provides a FakeSource class that implements the InboxSource protocol
for testing purposes. It stores items in memory and tracks calls to decide().
"""

from __future__ import annotations

from collections.abc import Callable

from django.db import connection

from accounts.review_inbox import NOT_FOUND, InboxDecisionError, InboxItem


class FakeSource:
    """Fake inbox source for testing."""

    def __init__(self, key: str = "fake_source", label: str = "Fake Source"):
        self.key = key
        self.label = label
        self.items_list: list[InboxItem] = []
        self.calls: list[dict] = []
        self.visible_rule: Callable = lambda request: True
        self.in_atomic = None

    def visible(self, request) -> bool:
        """Return whether the source is visible to the requester."""
        return self.visible_rule(request)

    def items(self, request) -> list[InboxItem]:
        """Return items in the source."""
        return list(self.items_list)

    def add(self, item_key, created, **kw) -> InboxItem:
        """Add an item to the source and return it."""
        item = InboxItem(
            source=self.key,
            item_key=item_key,
            title=kw.pop("title", f"Item {item_key}"),
            who=kw.pop("who", "Alice"),
            created=created,
            open_url=kw.pop("open_url", f"/open/{item_key}/"),
            **kw,
        )
        self.items_list.append(item)
        return item

    def preview(self, request, item_key: str) -> str:
        """Return HTML preview of the item."""
        for item in self.items_list:
            if item.item_key == item_key:
                return f"<div>Preview: {item.title}</div>"
        raise InboxDecisionError(NOT_FOUND)

    def decide(self, request, item_key: str, action: str, reason: str) -> str:
        """Process a decision and return toast text."""
        self.in_atomic = connection.in_atomic_block
        self.calls.append(
            {
                "item_key": item_key,
                "action": action,
                "reason": reason,
            }
        )
        # Remove the item from the list
        self.items_list = [item for item in self.items_list if item.item_key != item_key]
        if action == "approve":
            return f"Approved {item_key}"
        return f"Rejected {item_key}"
