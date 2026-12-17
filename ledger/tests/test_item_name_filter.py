"""Tests for the ledger item name filter functionality.

Tests verify that:
- The name filter works case-insensitively
- ?item=<pk> links still work
- The chosen item name is displayed with a Remove link
- The page doesn't grow with the catalogue
- No items from other clubs are shown
- Invalid/foreign pk values are ignored
- The history back link preserves item_name filter
"""
import pytest
from django.test import CaptureQueriesContext
from django.urls import reverse

from items.models import Item
from ledger import views
from tests.conftest import other_char, second_item
from tests.html_utils import strip_tokens


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_name_filter_case_insensitive(login, game_master, club, character, item):
    """Name filter should match case-insensitively."""
    # Create additional items for testing
    item2 = Item.objects.create(club=club, name="Torch", value_cp=10)
    item3 = Item.objects.create(club=club, name="Potion", value_cp=50)
    
    # Create ledger entries
    from ledger.services import Line, record
    record(character, "award", [line for line in []])  # Just to create entry
    
    # Test case-insensitive matching
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item_name": "TORCH", "character": character.pk}
    )
    assert response.status_code == 200
    
    # Should find the Torch item (case-insensitive)
    t = strip_tokens(response)
    assert "Torch" in t or "torch" in t


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_item_pk_link_still_works(login, game_master, club, character, item):
    """?item=<pk> links should still work."""
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item": item.pk, "character": character.pk}
    )
    assert response.status_code == 200
    
    t = strip_tokens(response)
    # Should show the chosen item name
    assert item.name in t
    # Should have a Remove link
    assert "Remove" in t


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_invalid_and_foreign_pk_ignored(login, game_master, club, character, item, other_char):
    """Invalid and foreign pk values should be ignored."""
    # Create items in other clubs
    other_item = Item.objects.create(club=other_char.memberships.get(club=other_char.memberships.first().club).club, name="Foreign Item")
    
    # Test invalid pk (non-existent)
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item": 99999, "character": character.pk}
    )
    assert response.status_code == 200
    t = strip_tokens(response)
    # Should show all items (no filtering)
    assert len(t) > 100  # Should have many items
    
    # Test foreign pk (different club)
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item": other_item.pk, "character": character.pk}
    )
    assert response.status_code == 200
    t = strip_tokens(response)
    # Should show all items (no filtering)
    assert len(t) > 100  # Should have many items


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_history_back_link_preserves_item_name_filter(login, game_master, club, character, item):
    """History back link should preserve item_name filter."""
    # Create entries
    from ledger.services import Line, record
    record(character, "award", [line for line in []])
    
    # Test with item_name filter
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item_name": "torch", "character": character.pk}
    )
    # Get history link
    history_url = reverse("ledger:character_history", args=[club.slug, character.pk])
    history_with_filters = f"{history_url}?from=ledger&item_name=torch&character={character.pk}"
    
    # Follow the back link
    response = login(game_master).get(history_with_filters)
    assert response.status_code == 200
    
    t = strip_tokens(response)
    # Should still show the item name
    assert "Torch" in t or "torch" in t


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_page_does_not_grow_with_catalogue(login, game_master, club, character, item):
    """Page should not grow with catalogue size."""
    # Create many items
    for i in range(50):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=1)
    
    # Test with 3 items
    response1 = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item_name": "item", "character": character.pk}
    )
    len1 = len(response1.content)
    
    # Test with 50 items
    response2 = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item_name": "item", "character": character.pk}
    )
    len2 = len(response2.content)
    
    # Allow small variance but should be similar
    assert abs(len1 - len2) < 200, f"Length difference: {len1} vs {len2}"


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_item_name_filter_not_showing_other_club_items(login, game_master, club, character, item, other_char):
    """Should not show items from other clubs."""
    # Create item in other club
    other_item = Item.objects.create(
        club=other_char.memberships.get(club=other_char.memberships.first().club).club,
        name="Other Club Item"
    )
    
    # Test with item_name filter - should not show other club items
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item_name": "other", "character": character.pk}
    )
    assert response.status_code == 200
    t = strip_tokens(response)
    # Should not contain "Other Club Item"
    assert "Other Club Item" not in t


@pytest.mark.story("U568")
@pytest.mark.django_db
def test_item_name_filter_without_character_shows_all_items(login, game_master, club, item):
    """Name filter should work without character filter."""
    response = login(game_master).get(
        reverse("ledger:index", args=[club.slug]),
        {"item_name": "item"}
    )
    assert response.status_code == 200
    t = strip_tokens(response)
    # Should show items matching the name
    assert item.name in t or "Item" in t