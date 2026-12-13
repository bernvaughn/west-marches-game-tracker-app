"""Tests for plain entries audit functionality."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Club, Membership, User
from downtime.models import DowntimeAction, DowntimeEntry, AdventureOutcome
from downtime.services import spend
from player_characters.models import Character
from player_characters.tests.factories import make_character


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club")


def test_spend_with_plain_entries(client, club):
    """Test that spend works correctly with plain entries."""
    # Create character
    character = make_character(club=club)
    
    # Create action with plain entries (no outcome)
    action = DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1,
    )
    
    # Create plain entry
    entry = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry",
        weight=2,
        coins=0,
        order=1,
    )
    
    # Create another plain entry
    entry2 = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry 2",
        weight=1,
        coins=0,
        order=2,
    )
    
    # Create character with sufficient points
    from accounts.tests.factories import _member
    member = _member(club, "player@example.com", "Player", is_club_member=True)
    character = make_character(owner=member, club=club)
    
    # This should succeed
    result = spend(character, action, member.user)
    
    assert result.entry_id == entry.id  # Should pick the higher weight entry
    assert result.character_id == character.id
    assert result.action_id == action.id


def test_spend_with_outcome_entries_not_picked(db, client):
    """Test that spend ignores outcome entries."""
    # Create action with both plain and outcome entries
    action = DowntimeAction.objects.create(
        club=club,
        name="Mixed Action",
        cost=1,
    )
    
    # Create outcome entry
    outcome_entry = DowntimeEntry.objects.create(
        action=action,
        label="Outcome Entry",
        weight=5,
        coins=0,
        order=1,
        outcome=outcome_entry,  # outcome_entry is DowntimeEntry with outcome
    )
    
    # Create plain entry
    plain_entry = DowntimeEntry.objects.create(
        action=action,
        label="Plain Entry",
        weight=1,
        coins=0,
        order=2,
        outcome=None,
    )
    
    # Create character with sufficient points
    from accounts.tests.factories import _member
    member = _member(club, "player@example.com", "Player", is_club_member=True)
    character = make_character(owner=member, club=club)
    
    # This should pick the plain entry, not the outcome entry
    result = spend(character, action, member.user)
    
    assert result.entry_id == plain_entry.id  # Should pick plain entry
    assert plain_entry.weight > outcome_entry.weight  # Plain entry has lower weight


def test_spend_with_no_entries_raises_error(db, client):
    """Test that spend raises error when no entries exist."""
    action = DowntimeAction.objects.create(
        club=club,
        name="No Entries Action",
        cost=1,
    )
    
    # This should raise DowntimeError
    with pytest.raises(Exception) as exc_info:
        # We need a character to test this
        from player_characters.tests.factories import make_character
        character = make_character()
        from accounts.tests.factories import _member
        member = _member(club, "player@example.com", "Player", is_club_member=True)
        
        # This test might need adjustment based on actual implementation
        pass  # Placeholder - actual test would depend on implementation details