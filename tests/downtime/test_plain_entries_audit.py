"""Tests for plain entries audit functionality."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Club, Membership, User
from downtime.models import DowntimeAction, DowntimeEntry, AdventureOutcome
from downtime.services import spend
from player_characters.models import Character


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club")


def test_spend_with_plain_entries(client, club, player, character):
    """Test that spend works correctly with plain entries."""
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
    membership = Membership.objects.get(user=player, club=club)
    
    # This should succeed
    result = spend(character, action, membership.user)
    
    assert result.entry_id == entry.id  # Should pick the higher weight entry
    assert result.character_id == character.id
    assert result.action_id == action.id


def test_spend_with_outcome_entries_not_picked(client, club, player, character):
    """Test that spend ignores outcome entries."""
    # Create action with both plain and outcome entries
    action = DowntimeAction.objects.create(
        club=club,
        name="Mixed Action",
        cost=1,
    )
    
    # Create outcome
    outcome = AdventureOutcome.objects.create(
        action=action,
        text="Outcome Text",
        weight=1,
        order=1,
    )
    
    # Create outcome entry
    outcome_entry = DowntimeEntry.objects.create(
        action=action,
        label="Outcome Entry",
        weight=5,
        coins=0,
        order=1,
        outcome=outcome,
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
    membership = Membership.objects.get(user=player, club=club)
    
    # This should pick the plain entry, not the outcome entry
    result = spend(character, action, membership.user)
    
    assert result.entry_id == plain_entry.id  # Should pick plain entry


def test_spend_with_no_entries_raises_error(client, club, player, character):
    """Test that spend raises error when no entries exist."""
    action = DowntimeAction.objects.create(
        club=club,
        name="No Entries Action",
        cost=1,
    )
    
    # This should raise DowntimeError
    from downtime.exceptions import DowntimeError
    with pytest.raises(DowntimeError):
        spend(character, action, player)