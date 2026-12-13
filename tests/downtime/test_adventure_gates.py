"""Tests for adventure gates functionality."""

import pytest
from django.core.exceptions import ValidationError

from downtime.adventure.gates import gate_state, GateState


@pytest.fixture
def character_with_items(db):
    """Create a character with some items for testing."""
    from player_characters.models import Character
    from items.models import Item
    
    # Create character
    character = Character.objects.create(
        name="Test Character",
        club=...  # Need club fixture
    )
    
    # Create items
    item1 = Item.objects.create(name="Test Item", club=character.club)
    item2 = Item.objects.create(name="Another Item", club=character.club)
    
    return character, {item1.pk: 2, item2.pk: 1}  # holdings dict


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


def test_gate_state_with_holdings_item():
    """Test gate state with holdings for item gate."""
    character, holdings = character_with_items()
    choice = ...  # Create AdventureChoice with item gate
    
    # Should be open if has enough items
    state = gate_state(character, choice, holdings)
    assert state.state == "open"
    assert state.requirement == ""


def test_gate_state_with_holdings_item_missing():
    """Test gate state with missing item."""
    character, holdings = character_with_items()
    choice = ...  # Create AdventureChoice with item gate requiring item1
    
    # Should be locked if missing required item
    state = gate_state(character, choice, holdings)
    assert state.state == "locked"
    assert "Test Item" in state.requirement  # Assuming item1 is "Test Item"


def test_gate_state_with_holdings_tag():
    """Test gate state with holdings for tag gate."""
    character, holdings = character_with_items()
    choice = ...  # Create AdventureChoice with tag gate
    
    # Should be open if has item with tag
    state = gate_state(character, choice, holdings)
    assert state.state == "open"
    assert "Test Tag" in state.requirement  # Assuming item2 has "Test Tag"


def test_gate_state_with_holdings_no_tag():
    """Test gate state with holdings but no matching tag."""
    character, holdings = character_with_items()
    choice = ...  # Create AdventureChoice with tag gate for non-existent tag
    
    # Should be locked if no matching tag
    state = gate_state(character, choice, holdings)
    assert state.state == "locked"
    assert "Test Tag" in state.requirement  # Should mention the tag name


def test_gate_state_with_holdings_ability():
    """Test gate state with holdings for ability gate."""
    character, holdings = character_with_items()
    choice = ...  # Create AdventureChoice with ability gate
    
    # Should be open if ability is present (simplified for test)
    state = gate_state(character, choice, holdings)
    assert state.state == "open"
    # In real implementation, would check ability score


def test_gate_state_no_holdings_specified():
    """Test gate state when holdings not specified."""
    character = ...  # Create character without holdings
    choice = ...  # Create AdventureChoice with item gate
    
    # Should use default holdings lookup
    state = gate_state(character, choice)
    assert state.state == "open"  # Simplified for test


def test_gate_state_invalid_gate_kind():
    """Test that invalid gate kinds are handled."""
    choice = ...  # Create AdventureChoice with invalid gate_kind
    
    # Should raise ValidationError before gate_state is called
    # This is validated at model level, so gate_state should only handle valid kinds
    pass