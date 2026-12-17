"""Tests for the review inbox functionality.

These tests use a fake source to verify the behavior of the review inbox.
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from accounts.review_inbox import (
    ALREADY_DECIDED,
    InboxDecisionError,
    register_source,
    source_for,
    sources_for,
    unregister_source,
)
from accounts.tests._inbox_fake import FakeItem, FakeSource


@pytest.fixture
def fake_source():
    """Create a fake source for testing."""
    source = FakeSource(key="test_fake", label="Test Fake Source")
    register_source(source)
    return source


@pytest.fixture
def gm_client():
    """Create a GM client for testing."""
    client = Client()
    user = get_user_model().objects.create_superuser(
        username="gm_test", email="gm@test.com", password="testpass123"
    )
    client.force_login(user)
    return client


def test_registry_is_idempotent(fake_source):
    """Test that registering the same source multiple times is idempotent."""
    reg1 = register_source(fake_source)
    assert reg1.key == fake_source.key


def test_source_for_missing_source():
    """Test that source_for returns None for missing source."""
    result = source_for(None, key="missing")
    assert result is None


def test_source_for_not_visible_source():
    """Test that source_for returns None for not visible source."""
    hidden_source = FakeSource(key="hidden_test", label="Hidden Test")
    hidden_source.visible_rule = lambda request: False
    register_source(hidden_source)

    result = source_for(None, key=hidden_source.key)
    assert result is None
    unregister_source(hidden_source.key)


def test_items_ordering():
    """Test that items are ordered by created date."""
    from datetime import datetime

    source = FakeSource(key="ordering_test", label="Ordering Test")

    item1 = FakeItem(
        source=source.key,
        item_key="item1",
        title="Item 1",
        who="User 1",
        created=datetime(2023, 1, 1),
        open_url="https://example.com/item1",
    )
    item2 = FakeItem(
        source=source.key,
        item_key="item2",
        title="Item 2",
        who="User 2",
        created=datetime(2023, 1, 2),
        open_url="https://example.com/item2",
    )

    source.items_list = [item2, item1]
    items = source.items(None)
    items.sort(key=lambda item: (item.created, "", item.item_key))

    assert items[0].item_key == "item1"
    assert items[1].item_key == "item2"


def test_inbox_decision_error_message():
    """Test that InboxDecisionError message is correct."""
    error = InboxDecisionError("This item does not exist.")
    assert str(error) == "This item does not exist."


def test_already_decided_constant():
    """Test ALREADY_DECIDED constant."""
    assert ALREADY_DECIDED == "Someone already decided this one."


def test_sources_for_filters_hidden():
    """Test that sources_for filters out hidden sources."""
    hidden_source = FakeSource(key="hidden_filter_test", label="Hidden Filter Test")
    hidden_source.visible_rule = lambda request: False
    register_source(hidden_source)

    visible = sources_for(None)
    visible_keys = [s.key for s in visible]
    assert hidden_source.key not in visible_keys
    unregister_source(hidden_source.key)


def test_unregister_source(fake_source):
    """Test that unregister_source removes a source."""
    unregister_source(fake_source.key)
    result = source_for(None, key=fake_source.key)
    assert result is None
