"""Fake inbox source for testing the review inbox.

This module provides a FakeSource class that implements the InboxSource protocol
for testing purposes. It stores items in memory and tracks calls to decide().
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from accounts.review_inbox import InboxItem


@dataclass(frozen=True)
class FakeItem:
    """A fake inbox item."""

    source: str
    item_key: str
    title: str
    who: str
    created: datetime
    open_url: str
    quick_approve: bool = True
    quick_reject: bool = True


class FakeSource:
    """Fake inbox source for testing."""

    def __init__(self, key: str = "fake_source", label: str = "Fake Source"):
        self.key = key
        self.label = label
        self.items_list: list[FakeItem] = []
        self.calls: list[dict] = []
        self.visible_rule: Callable = lambda request: True
        self.quick_approve = True
        self.quick_reject = True

    def visible(self, request) -> bool:
        """Return whether the source is visible to the requester."""
        return self.visible_rule(request)

    def items(self, request) -> list[InboxItem]:
        """Return items in the source."""
        return [
            InboxItem(
                source=item.source,
                item_key=item.item_key,
                title=item.title,
                who=item.who,
                created=item.created,
                open_url=item.open_url,
                quick_approve=item.quick_approve,
                quick_reject=item.quick_reject,
            )
            for item in self.items_list
        ]

    def preview(self, request, item_key: str) -> str:
        """Return HTML preview of the item."""
        for item in self.items_list:
            if item.item_key == item_key:
                return f"<div>Preview: {item.title}</div>"
        return ""

    def decide(self, request, item_key: str, action: str, reason: str) -> str:
        """Process a decision and return toast text."""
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
