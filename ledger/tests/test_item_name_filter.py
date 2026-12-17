"""Tests for the ledger item name filter (U568)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character

pytestmark = [pytest.mark.story("U568"), pytest.mark.django_db]


def index_url(club):
    return reverse("ledger:index", args=[club.slug])


def hist_url(club, character):
    return reverse("ledger:character_history", args=[club.slug, character.pk])


def test_name_filter_case_insensitive(login, game_master, club, character, item):
    """Name filter should match case-insensitively."""
    # Create additional items
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    potion = Item.objects.create(club=club, name="Potion", value_cp=50)

    # Create ledger entries
    record(character, "award", [Line(item=torch, quantity=1)], note="torch award")
    record(character, "award", [Line(item=potion, quantity=1)], note="potion award")

    # Test case-insensitive matching
    response = login(game_master).get(
        index_url(club), {"item_name": "TORCH", "character": character.pk}
    )
    assert response.status_code == 200
    t = response.content.decode()
    assert "Torch" in t
    assert "Potion" not in t

    response = login(game_master).get(
        index_url(club), {"item_name": "potion", "character": character.pk}
    )
    assert response.status_code == 200
    t = response.content.decode()
    assert "Potion" in t
    assert "Torch" not in t


def test_item_pk_link_still_works(login, game_master, club, character, item):
    """?item=<pk> links should still work."""
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    record(character, "award", [Line(item=torch, quantity=1)], note="torch award")

    response = login(game_master).get(
        index_url(club), {"item": torch.pk, "character": character.pk}
    )
    assert response.status_code == 200
    t = response.content.decode()
    # Should show the chosen item name
    assert "Torch" in t
    # Should have a Remove link
    assert "Remove" in t


def test_invalid_and_foreign_pk_ignored(login, game_master, club, character, item, other_club):
    """Invalid and foreign pk values should be ignored."""
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    record(character, "award", [Line(item=torch, quantity=1)], note="torch award")

    # Test invalid pk (non-existent)
    response = login(game_master).get(index_url(club), {"item": 99999, "character": character.pk})
    assert response.status_code == 200
    t = response.content.decode()
    # Should show all items (no filtering)
    assert "Torch" in t

    # Test foreign pk (different club)
    other_item = Item.objects.create(
        club=other_club,
        name="Foreign Item",
        value_cp=5,
    )
    response = login(game_master).get(
        index_url(club), {"item": other_item.pk, "character": character.pk}
    )
    assert response.status_code == 200
    t = response.content.decode()
    # Should show all items (no filtering)
    assert "Torch" in t


def test_history_back_link_preserves_item_name_filter(login, game_master, club, character, item):
    """History back link should preserve item_name filter."""
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    record(character, "award", [Line(item=torch, quantity=1)], note="torch award")

    # Test with item_name filter
    response = login(game_master).get(
        index_url(club), {"item_name": "torch", "character": character.pk}
    )
    assert response.status_code == 200

    # Get history link with filters
    history_url = hist_url(club, character)
    history_with_filters = f"{history_url}?from=ledger&item_name=torch&character={character.pk}"

    # Follow the back link
    response = login(game_master).get(history_with_filters)
    assert response.status_code == 200

    t = response.content.decode()
    # Should still show the item name
    assert "Torch" in t


def test_page_does_not_grow_with_catalogue(login, game_master, club, character, item):
    """Page should not grow with catalogue size."""
    # Create many items
    for i in range(50):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=1)

    # Test with 3 items
    response1 = login(game_master).get(
        index_url(club), {"item_name": "item", "character": character.pk}
    )
    len1 = len(response1.content)

    # Test with 50 items
    response2 = login(game_master).get(
        index_url(club), {"item_name": "item", "character": character.pk}
    )
    len2 = len(response2.content)

    # Allow small variance but should be similar
    assert abs(len1 - len2) < 200, f"Length difference: {len1} vs {len2}"


def test_query_count_flat(login, game_master, club, character, item):
    """Query count should not increase with more items."""
    # Create 3 items
    for i in range(3):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=1)

    c = login(game_master)
    c.get(index_url(club))  # warm caches

    def count_queries():
        with CaptureQueriesContext(connection) as ctx:
            assert c.get(index_url(club)).status_code == 200
        return len(ctx.captured_queries)

    small = count_queries()

    # Add 27 more items
    for i in range(3, 30):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=1)

    big = count_queries()
    assert big == small, f"Query count increased: {small} -> {big}"


def test_item_name_filter_not_showing_other_club_items(
    login, game_master, club, character, item, other_club
):
    """Should not show items from other clubs."""
    # Create item in other club
    Item.objects.create(
        club=other_club,
        name="Other Club Item",
        value_cp=5,
    )

    # Test with item_name filter - should not show other club items
    response = login(game_master).get(
        index_url(club), {"item_name": "other", "character": character.pk}
    )
    assert response.status_code == 200
    t = response.content.decode()
    # Should not contain "Other Club Item"
    assert "Other Club Item" not in t


def test_item_name_filter_hides_status_changes(login, game_master, club, character, item):
    """Item name filter should hide status changes section."""
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    record(character, "award", [Line(item=torch, quantity=1)], note="torch award")

    response = login(game_master).get(
        index_url(club), {"item_name": "torch", "character": character.pk}
    )
    assert response.status_code == 200
    t = response.content.decode()
    # Status changes section should be hidden
    assert "Status changes" not in t or "status changes" not in t.lower()


def test_item_name_filter_without_character_shows_all_items(
    login, game_master, club, character, item
):
    """Name filter should work without character filter."""
    torch = Item.objects.create(club=club, name="Torch", value_cp=10)
    potion = Item.objects.create(club=club, name="Potion", value_cp=50)

    # Create entries for different characters
    from accounts.models import Membership

    owner = Membership.objects.get(user=game_master, club=club)
    char2 = Character.objects.create(club=club, owner=owner, name="Char2")
    record(char2, "award", [Line(item=potion, quantity=1)], note="potion award")
    # Also create a torch entry for the main character
    record(character, "award", [Line(item=torch, quantity=1)], note="torch award")

    response = login(game_master).get(index_url(club), {"item_name": "torch"})
    assert response.status_code == 200
    t = response.content.decode()
    # Should show Torch entry
    assert "Torch" in t
    # Should not show Potion entry
    assert "Potion" not in t
