"""Tests for player_items admin changelist and change form."""

import pytest
from django.urls import reverse

from player_items.models import PlayerItem

pytestmark = pytest.mark.django_db


def test_playeritem_admin_changelist_and_change(site_admin, login, club, character):
    """PlayerItem changelist loads and change form works."""
    client = login(site_admin)

    # Changelist
    url = reverse("admin:player_items_playeritem_changelist")
    response = client.get(url)
    assert response.status_code == 200

    # Create instance and test change form
    item = PlayerItem.objects.create(
        club=club,
        character=character,
        name="Test Item",
        quantity=1,
    )
    url = reverse("admin:player_items_playeritem_change", args=[item.pk])
    response = client.get(url)
    assert response.status_code == 200
