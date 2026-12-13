"""Tests for adventure gates functionality."""

import pytest

from downtime.adventure.gates import GateState, gate_state
from downtime.models import AdventureChoice, AdventurePrompt, DowntimeAction
from items.models import Item, ItemTag
from player_characters.models import Character


@pytest.fixture
def club(db):
    from accounts.models import Club

    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def action(db, club):
    return DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1,
    )


@pytest.fixture
def prompt(db, action):
    return AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )


@pytest.fixture
def character(db, club):
    from accounts.models import Membership, User

    user = User.objects.create_user("test@example.com", password="pw", display_name="Test")
    membership = Membership.objects.create(user=user, club=club)
    return Character.objects.create(club=club, owner=membership, name="Test Character")


@pytest.fixture
def character_with_items(db, club, character):
    """Create a character with some items for testing."""
    # Create items
    item1 = Item.objects.create(name="Test Item", club=club)
    item2 = Item.objects.create(name="Another Item", club=club)
    item3 = Item.objects.create(name="Tagged Item", club=club)
    tag = ItemTag.objects.create(club=club, name="Test Tag")
    item3.tags.add(tag)

    return character, {item1.pk: 2, item2.pk: 1, item3.pk: 1}


def test_gate_state_open():
    """Test open gate state."""
    state = GateState.open()
    assert state.state == "open"
    assert state.requirement == ""


def test_gate_state_locked_item():
    """Test locked gate with item."""
    state = GateState.locked("Test Item")
    assert state.state == "locked"
    assert "Test Item" in state.requirement


def test_gate_state_locked_tag():
    """Test locked gate with tag."""
    state = GateState.locked("Test Tag")
    assert state.state == "locked"
    assert "Test Tag" in state.requirement


def test_gate_state_hidden_ability():
    """Test hidden gate with ability."""
    state = GateState.hidden("Test Ability", 5)
    assert state.state == "hidden"
    assert "Test Ability" in state.requirement
    assert "5" in state.requirement


def test_gate_state_hidden_no_requirement():
    """Test hidden gate with no requirement."""
    state = GateState.hidden()
    assert state.state == "hidden"
    assert state.requirement == ""


def test_gate_state_with_holdings_item(prompt, character_with_items):
    """Test gate state with holdings for item gate."""
    character, holdings = character_with_items
    item1 = Item.objects.get(name="Test Item")

    choice = AdventureChoice.objects.create(
        prompt=prompt,
        label="Item Choice",
        order=1,
        gate_kind="item",
        gate_item=item1,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )

    # Should be open if has enough items
    state = gate_state(character, choice, holdings)
    assert state.state == "open"
    assert state.requirement == ""


def test_gate_state_with_holdings_item_missing(prompt, character_with_items):
    """Test gate state with missing item."""
    character, holdings = character_with_items
    item1 = Item.objects.get(name="Test Item")

    choice = AdventureChoice.objects.create(
        prompt=prompt,
        label="Item Choice",
        order=1,
        gate_kind="item",
        gate_item=item1,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )

    # Should be locked if missing required item (item1 has 2 in holdings, but we test with 0)
    empty_holdings = {}
    state = gate_state(character, choice, empty_holdings)
    assert state.state == "locked"
    assert "Test Item" in state.requirement


def test_gate_state_with_holdings_tag(prompt, character_with_items):
    """Test gate state with holdings for tag gate."""
    character, holdings = character_with_items
    tag = ItemTag.objects.get(name="Test Tag")

    choice = AdventureChoice.objects.create(
        prompt=prompt,
        label="Tag Choice",
        order=1,
        gate_kind="tag",
        gate_item=None,
        gate_tag=tag,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )

    # Should be open if has item with tag
    state = gate_state(character, choice, holdings)
    assert state.state == "open"
    # Note: the current implementation doesn't return requirement for open tag gates


def test_gate_state_with_holdings_no_tag(prompt, character_with_items):
    """Test gate state with holdings but no matching tag."""
    character, holdings = character_with_items
    tag = ItemTag.objects.create(club=character.club, name="NonExistentTag")

    choice = AdventureChoice.objects.create(
        prompt=prompt,
        label="Tag Choice",
        order=1,
        gate_kind="tag",
        gate_item=None,
        gate_tag=tag,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )

    # Should be locked if no matching tag
    state = gate_state(character, choice, holdings)
    assert state.state == "locked"
    assert "NonExistentTag" in state.requirement


def test_gate_state_with_holdings_ability(prompt, character_with_items):
    """Test gate state with holdings for ability gate."""
    character, holdings = character_with_items

    choice = AdventureChoice.objects.create(
        prompt=prompt,
        label="Ability Choice",
        order=1,
        gate_kind="ability",
        gate_item=None,
        gate_tag=None,
        gate_ability="strength",
        gate_min=5,
        next_prompt=None,
        outcome=None,
    )

    # Should be open if ability is present (simplified for test)
    state = gate_state(character, choice, holdings)
    assert state.state == "open"


def test_gate_state_no_holdings_specified(db, character, prompt):
    """Test gate state when holdings not specified."""
    item1 = Item.objects.create(name="Test Item", club=character.club)

    choice = AdventureChoice.objects.create(
        prompt=prompt,
        label="Item Choice",
        order=1,
        gate_kind="item",
        gate_item=item1,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )

    # Should use default holdings lookup (will be empty, so locked)
    state = gate_state(character, choice)
    assert state.state == "locked"
    assert "Test Item" in state.requirement


def test_gate_state_invalid_gate_kind():
    """Test that invalid gate kinds are handled."""
    # This is validated at model level, so gate_state should only handle valid kinds
    # This test just ensures the function doesn't crash on unknown kinds
    from types import SimpleNamespace

    choice = SimpleNamespace(
        gate_kind="unknown",
        gate_item=None,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
    )

    state = gate_state(None, choice)
    # Fallback returns open for unknown kinds
    assert state.state == "open"
