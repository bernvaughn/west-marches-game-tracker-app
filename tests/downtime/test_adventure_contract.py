"""Tests for the adventure contract models."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from accounts.models import Club
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeAction,
    DowntimeEntry,
)
from player_characters.models import Character


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def action(db, club):
    return DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        description="Test description",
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
def choice(db, prompt):
    return AdventureChoice.objects.create(
        prompt=prompt,
        label="Choice 1",
        order=1,
    )


@pytest.fixture
def outcome(db, action):
    return AdventureOutcome.objects.create(
        action=action,
        text="Outcome Text",
        weight=1,
        order=1,
    )


def test_adventure_prompt_constraints(db, action):
    """Test that only one root prompt is allowed per action."""
    # Create a valid root prompt
    root_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Valid Root",
        order=1,
        is_root=True,
    )
    
    # Try to create another root prompt - should fail
    with pytest.raises(ValidationError) as exc:
        AdventurePrompt.objects.create(
            action=action,
            text="Another Root",
            order=2,
            is_root=True,
        )
    
    assert "adventure_prompt_one_root_per_action" in str(exc.value)


def test_adventure_choice_exactly_one_target(db, prompt, choice, outcome):
    """Test that exactly one target is specified for a choice."""
    # Valid choice with next_prompt
    choice_with_prompt = AdventureChoice.objects.create(
        prompt=prompt,
        label="Choice 1",
        order=1,
        next_prompt=prompt,  # Same prompt - valid for testing
        outcome=None,
    )
    
    # Valid choice with outcome
    choice_with_outcome = AdventureChoice.objects.create(
        prompt=prompt,
        label="Choice 2",
        order=2,
        next_prompt=None,
        outcome=outcome,
    )
    
    # Invalid choice with both targets
    with pytest.raises(ValidationError) as exc:
        AdventureChoice.objects.create(
            prompt=prompt,
            label="Invalid Choice",
            order=3,
            next_prompt=prompt,
            outcome=outcome,
        )
    
    assert "adventure_choice_exactly_one_target" in str(exc.value)


def test_adventure_choice_gate_validations(db, prompt, choice):
    """Test gate validation constraints."""
    # Test item gate
    item = ...  # Create an item
    choice_item = AdventureChoice.objects.create(
        prompt=prompt,
        label="Item Choice",
        order=1,
        gate_kind="item",
        gate_item=item,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    
    # Test tag gate
    choice_tag = AdventureChoice.objects.create(
        prompt=prompt,
        label="Tag Choice",
        order=2,
        gate_kind="tag",
        gate_item=None,
        gate_tag=item,  # Using item as tag for test
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    
    # Test ability gate
    choice_ability = AdventureChoice.objects.create(
        prompt=prompt,
        label="Ability Choice",
        order=3,
        gate_kind="ability",
        gate_item=None,
        gate_tag=None,
        gate_ability="test_ability",
        gate_min=5,
        next_prompt=None,
        outcome=None,
    )
    
    # Test invalid gate kind
    with pytest.raises(ValidationError) as exc:
        AdventureChoice.objects.create(
            prompt=prompt,
            label="Invalid Gate",
            order=4,
            gate_kind="invalid",
            gate_item=None,
            gate_tag=None,
            gate_ability=None,
            gate_min=None,
            next_prompt=None,
            outcome=None,
        )
    
    assert "adventure_choice_gate_kind_valid" in str(exc.value)


def test_adventure_choice_exactly_one_gate(db, prompt, choice):
    """Test that exactly one gate is specified."""
    # Valid choice with item gate
    item = ...  # Create an item
    choice_item = AdventureChoice.objects.create(
        prompt=prompt,
        label="Item Choice",
        order=1,
        gate_kind="item",
        gate_item=item,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    
    # Valid choice with tag gate
    choice_tag = AdventureChoice.objects.create(
        prompt=prompt,
        label="Tag Choice",
        order=2,
        gate_kind="tag",
        gate_item=None,
        gate_tag=item,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    
    # Valid choice with ability gate
    choice_ability = AdventureChoice.objects.create(
        prompt=prompt,
        label="Ability Choice",
        order=2,
        gate_kind="ability",
        gate_item=None,
        gate_tag=None,
        gate_ability="test_ability",
        gate_min=5,
        next_prompt=None,
        outcome=None,
    )
    
    # Invalid choice with no gate
    with pytest.raises(ValidationError) as exc:
        AdventureChoice.objects.create(
            prompt=prompt,
            label="No Gate",
            order=2,
            gate_kind="",
            gate_item=None,
            gate_tag=None,
            gate_ability=None,
            gate_min=None,
            next_prompt=None,
            outcome=None,
        )
    
    assert "adventure_choice_exactly_one_gate" in str(exc.value)


def test_adventure_choice_exactly_one_target(db, prompt, choice):
    """Test exactly one target constraint."""
    # Valid choice with next_prompt only
    choice_next = AdventureChoice.objects.create(
        prompt=prompt,
        label="Next Choice",
        order=1,
        next_prompt=prompt,
        outcome=None,
    )
    
    # Valid choice with outcome only
    choice_outcome = AdventureChoice.objects.create(
        prompt=prompt,
        label="Outcome Choice",
        order=2,
        next_prompt=None,
        outcome=outcome,
    )
    
    # Invalid choice with both
    with pytest.raises(ValidationError) as exc:
        AdventureChoice.objects.create(
            prompt=prompt,
            label="Both Targets",
            order=2,
            next_prompt=prompt,
            outcome=outcome,
        )
    
    assert "adventure_choice_exactly_one_target" in str(exc.value)


def test_adventure_run_constraints(db, action, prompt, outcome):
    """Test AdventureRun constraints."""
    # Create a valid run
    run = AdventureRun.objects.create(
        character=...,  # Need a character fixture
        action=action,
        current_prompt=prompt,
        result=None,
    )
    
    # Test that a run can't have both current_prompt and result
    with pytest.raises(ValidationError) as exc:
        AdventureRun.objects.create(
            character=...,
            action=action,
            current_prompt=prompt,
            result=outcome,  # This should fail
        )
    
    assert "adventure_run_current_and_result" in str(exc.value)
    
    # Test that a run can't be created twice for same character/action
    with pytest.raises(ValidationError) as exc:
        AdventureRun.objects.create(
            character=...,  # Same character
            action=action,
            current_prompt=prompt,
            result=None,
        )
    
    assert "adventure_run_one_unfinished" in str(exc.value)


def test_adventure_run_step_constraints(db, action, prompt, outcome):
    """Test AdventureRunStep constraints."""
    # Create run
    run = AdventureRun.objects.create(
        character=...,  # Need character
        action=action,
        current_prompt=prompt,
        result=None,
    )
    
    # Test order constraint
    with pytest.raises(ValidationError) as exc:
        AdventureRunStep.objects.create(
            run=run,
            order=0,  # Should be at least 1
            prompt_text="Test",
            choice_label="Test",
        )
    
    assert "adventure_run_step_order_min" in str(exc.value)


def test_downtime_entry_constraints(db, action, prompt):
    """Test DowntimeEntry constraints."""
    # Create entry
    entry = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry",
        weight=1,
        coins=0,
        order=1,
    )
    
    # Test weight constraint
    with pytest.raises(ValidationError) as exc:
        DowntimeEntry.objects.create(
            action=action,
            label="Zero Weight",
            weight=0,
            coins=0,
            order=1,
        )
    
    assert "downtime_entry_weight_min" in str(exc.value)
    
    # Test coins constraint
    with pytest.raises(ValidationError) as exc:
        DowntimeEntry.objects.create(
            action=action,
            label="Negative Coins",
            weight=1,
            coins=-1,
            order=1,
        )
    
    assert "downtime_entry_coins_min" in str(exc.value)


def test_downtime_result_constraints(db, action, prompt, outcome):
    """Test DowntimeResult constraints."""
    # Create entry and outcome
    entry = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry",
        weight=1,
        coins=0,
        order=1,
        outcome=outcome,
    )
    
    # Create result
    result = DowntimeResult.objects.create(
        character=...,  # Need character
        action=action,
        entry=entry,
    )
    
    # Test that entry can't be null for outcome entries
    with pytest.raises(ValidationError) as exc:
        DowntimeEntry.objects.create(
            action=action,
            label="Entry Without Outcome",
            weight=1,
            coins=0,
            order=1,
            outcome=None,  # This should be allowed for plain entries
        )
    
    # But outcome entries must have outcome
    with pytest.raises(ValidationError) as exc:
        DowntimeEntry.objects.create(
            action=action,
            label="Outcome Entry",
            weight=1,
            coins=0,
            order=1,
            outcome=None,  # This should fail for outcome entries
        )
    
    assert "adventure_run_current_and_result" in str(exc.value)  # This is a proxy check


def test_downtime_action_is_adventure(db, action, prompt):
    """Test that action correctly identifies as adventure."""
    # Create root prompt
    root_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )
    
    # Action should be adventure
    assert action.is_adventure() is True
    
    # Create non-root prompt
    non_root_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Non-root Prompt",
        order=2,
        is_root=False,
    )
    
    # Action should still be adventure (has prompts)
    assert action.is_adventure() is True


def test_downtime_entry_is_adventure(db, action, prompt):
    """Test that entry correctly identifies as adventure."""
    # Create entry with outcome
    entry = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry",
        weight=1,
        coins=0,
        order=1,
        outcome=outcome,
    )
    
    # Entry should not be adventure (has outcome)
    assert entry.action.is_adventure() is True
    
    # Create entry without outcome (plain entry)
    plain_entry = DowntimeEntry.objects.create(
        action=action,
        label="Plain Entry",
        weight=1,
        coins=0,
        order=2,
        outcome=None,
    )
    
    # Plain entry's action should be adventure (has root prompt)
    assert plain_entry.action.is_adventure() is True


def test_downtime_action_plain_entries(db, action, prompt):
    """Test that plain_entries method works correctly."""
    # Create action with root prompt
    root_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )
    
    # Create action with regular prompt
    regular_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Regular Prompt",
        order=2,
        is_root=False,
    )
    
    # Action with only root prompt should have plain entries
    plain_entries = list(action.with_plain_entries())
    assert len(plain_entries) == 1
    assert plain_entries[0].is_root is True
    
    # Action with only regular prompt should have no plain entries
    action2 = DowntimeAction.objects.create(
        club=...,  # Need club
        name="Action 2",
        description="Test",
        cost=1,
    )
    action2.adventure_prompts.add(regular_prompt)
    plain_entries2 = list(action2.with_plain_entries())
    assert len(plain_entries2) == 0


def test_downtime_action_with_plain_and_outcome_entries(db, action, prompt):
    """Test action with both plain and outcome entries."""
    # Create action
    action = DowntimeAction.objects.create(
        club=...,  # Need club
        name="Mixed Action",
        description="Test",
        cost=1,
    )
    
    # Create root prompt
    root_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )
    
    # Create regular prompt
    regular_prompt = AdventurePrompt.objects.create(
        action=action,
        text="Regular Prompt",
        order=2,
        is_root=False,
    )
    
    # Create entry with outcome
    entry_with_outcome = DowntimeEntry.objects.create(
        action=action,
        label="Outcome Entry",
        weight=1,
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
    
    # Action should have plain entries
    plain_entries = list(action.with_plain_entries())
    assert len(plain_entries) == 1
    assert plain_entry.is_root is True  # Should be root entry
    
    # Action should not be adventure (has outcome)
    assert action.is_adventure() is False