"""Tests for items admin list pages."""

import pytest
from django.urls import reverse

from items.models import Item

pytestmark = pytest.mark.django_db


def test_item_admin_changelist_and_change(site_admin, login, club):
    """ItemAdmin changelist loads and change form works."""
    client = login(site_admin)

    # Changelist
    url = reverse("admin:items_item_changelist")
    response = client.get(url)
    assert response.status_code == 200

    # Create instance
    item = Item.objects.create(club=club, name="Test Item", value_cp=10)

    # Change form
    url = reverse("admin:items_item_change", args=[item.pk])
    response = client.get(url)
    assert response.status_code == 200


def test_item_admin_date_hierarchy():
    """ItemAdmin has date_hierarchy = club__created."""
    from items.admin import ItemAdmin

    assert ItemAdmin.date_hierarchy == "club__created"


def test_item_admin_ordering():
    """ItemAdmin has ordering = [-club__created]."""
    from items.admin import ItemAdmin

    assert ItemAdmin.ordering == ["-club__created"]
