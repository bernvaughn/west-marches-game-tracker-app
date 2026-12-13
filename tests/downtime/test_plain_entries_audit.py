"""Tests for plain entries audit functionality."""

import pytest

from accounts.models import Club, Membership, User
from downtime.models import AdventureOutcome, AdventurePrompt, DowntimeAction, DowntimeEntry
from downtime.services import DowntimeError, spend
from player_characters.models import Character


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def player(db, club):
    user = User.objects.create_user("player@example.com", password="pw", display_name="Player")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def character(db, club, player):
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=membership, name="Aria")


def test_spend_with_plain_entries(club, player, character):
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
    from downtime.services import award

    award(character, 5, note="Starting points", kind="award")

    # Use a fixed RNG for deterministic test
    import random

    rng = random.Random(42)

    # This should succeed
    result = spend(character, action, player, rng=rng)

    # Should pick one of the entries (with fixed seed, it's deterministic)
    assert result.entry_id in (entry.id, entry2.id)
    assert result.character_id == character.id
    assert result.action_id == action.id


def test_spend_with_outcome_entries_not_picked(club, player, character):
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
    DowntimeEntry.objects.create(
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
    from downtime.services import award

    award(character, 5, note="Starting points", kind="award")

    # This should pick the plain entry, not the outcome entry
    result = spend(character, action, player)

    assert result.entry_id == plain_entry.id  # Should pick plain entry


def test_spend_with_no_entries_raises_error(club, player, character):
    """Test that spend raises error when no entries exist."""
    action = DowntimeAction.objects.create(
        club=club,
        name="No Entries Action",
        cost=1,
    )

    from downtime.services import award

    award(character, 5, note="Starting points", kind="award")

    # This should raise DowntimeError
    with pytest.raises(DowntimeError):
        spend(character, action, player)


def test_spend_adventure_only_action_raises_error(club, player, character):
    """Test that spend raises error for adventure-only actions."""
    # Create adventure action with root prompt but no plain entries
    action = DowntimeAction.objects.create(
        club=club,
        name="Adventure Action",
        cost=1,
    )

    # Create root prompt (makes it an adventure)
    AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )

    # Create outcome entry (not plain)
    outcome = AdventureOutcome.objects.create(
        action=action,
        text="Outcome Text",
        weight=1,
        order=1,
    )
    DowntimeEntry.objects.create(
        action=action,
        label="Outcome Entry",
        weight=1,
        coins=0,
        order=1,
        outcome=outcome,
    )

    from downtime.services import award

    award(character, 5, note="Starting points", kind="award")

    # This should raise DowntimeError because it's an adventure-only action
    with pytest.raises(DowntimeError) as exc:
        spend(character, action, player)

    assert "adventure-only action" in str(exc.value).lower()
