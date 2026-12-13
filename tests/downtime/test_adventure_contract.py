"""Tests for the adventure contract models."""

import pytest
from django.core.exceptions import ValidationError

from accounts.models import Club
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeAction,
    DowntimeEntry,
    DowntimeResult,
)
from items.models import Item, ItemTag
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


@pytest.fixture
def item(db, club):
    return Item.objects.create(club=club, name="Test Item")


@pytest.fixture
def tag(db, club):
    return ItemTag.objects.create(club=club, name="Test Tag")


@pytest.fixture
def character(db, club):
    from accounts.models import Membership, User

    user = User.objects.create_user("test@example.com", password="pw", display_name="Test")
    membership = Membership.objects.create(user=user, club=club)
    return Character.objects.create(club=club, owner=membership, name="Test Character")


def test_adventure_prompt_constraints(db, action):
    """Test that only one root prompt is allowed per action."""
    # Create a valid root prompt
    AdventurePrompt.objects.create(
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


def test_adventure_choice_exactly_one_target(db, prompt, outcome):
    """Test that exactly one target is specified for a choice."""
    # Valid choice with next_prompt
    AdventureChoice.objects.create(
        prompt=prompt,
        label="Choice 1",
        order=1,
        next_prompt=prompt,  # Same prompt - valid for testing
        outcome=None,
    )

    # Valid choice with outcome
    AdventureChoice.objects.create(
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


def test_adventure_choice_gate_validations(db, prompt, item, tag):
    """Test gate validation constraints."""
    # Test item gate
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
    assert choice_item.gate_item == item

    # Test tag gate
    choice_tag = AdventureChoice.objects.create(
        prompt=prompt,
        label="Tag Choice",
        order=2,
        gate_kind="tag",
        gate_item=None,
        gate_tag=tag,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    assert choice_tag.gate_tag == tag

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
    assert choice_ability.gate_ability == "test_ability"
    assert choice_ability.gate_min == 5

    # Test invalid gate kind - Django's choices validation catches this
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

    # Both Django choices validation and our custom validation trigger
    assert (
        "adventure_choice_gate_kind_valid" in str(exc.value)
        or "valid choice" in str(exc.value).lower()
    )


def test_adventure_choice_exactly_one_gate(db, prompt, item, tag):
    """Test that exactly one gate is specified."""
    # Valid choice with item gate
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
    assert choice_item.gate_kind == "item"

    # Valid choice with tag gate
    choice_tag = AdventureChoice.objects.create(
        prompt=prompt,
        label="Tag Choice",
        order=2,
        gate_kind="tag",
        gate_item=None,
        gate_tag=tag,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    assert choice_tag.gate_kind == "tag"

    # Valid choice with ability gate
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
    assert choice_ability.gate_kind == "ability"

    # Invalid choice with no gate (empty gate_kind should be allowed for no gate)
    # Actually, empty gate_kind with all gate fields null is valid (no gate)
    choice_no_gate = AdventureChoice.objects.create(
        prompt=prompt,
        label="No Gate",
        order=4,
        gate_kind="",
        gate_item=None,
        gate_tag=None,
        gate_ability=None,
        gate_min=None,
        next_prompt=None,
        outcome=None,
    )
    assert choice_no_gate.gate_kind == ""

    # Invalid choice with item gate_kind but no item
    with pytest.raises(ValidationError) as exc:
        AdventureChoice.objects.create(
            prompt=prompt,
            label="Invalid Item Gate",
            order=5,
            gate_kind="item",
            gate_item=None,
            gate_tag=None,
            gate_ability=None,
            gate_min=None,
            next_prompt=None,
            outcome=None,
        )

    assert "adventure_choice_gate_valid" in str(exc.value)


def test_adventure_run_constraints(db, action, prompt, character):
    """Test AdventureRun constraints."""
    # Create a valid run
    run = AdventureRun.objects.create(
        character=character,
        action=action,
        current_prompt=prompt,
        result=None,
    )
    assert run.character == character

    # Test that a run can't have both current_prompt and result
    # First create a result
    from downtime.models import DowntimeResult

    result = DowntimeResult.objects.create(
        character=character,
        action=action,
        entry=None,
    )

    with pytest.raises(ValidationError) as exc:
        AdventureRun.objects.create(
            character=character,
            action=action,
            current_prompt=prompt,
            result=result,
        )

    assert "adventure_run_current_and_result" in str(exc.value)

    # Test that a run can't be created twice for same character/action (unfinished)
    with pytest.raises(ValidationError) as exc:
        AdventureRun.objects.create(
            character=character,
            action=action,
            current_prompt=prompt,
            result=None,
        )

    assert "adventure_run_one_unfinished" in str(exc.value)


def test_adventure_run_step_constraints(db, action, prompt, character):
    """Test AdventureRunStep constraints."""
    # Create run
    run = AdventureRun.objects.create(
        character=character,
        action=action,
        current_prompt=prompt,
        result=None,
    )

    # Test order constraint - should fail for order < 1
    with pytest.raises(ValidationError) as exc:
        AdventureRunStep.objects.create(
            run=run,
            order=0,  # Should be at least 1
            prompt_text="Test",
            choice_label="Test",
        )

    assert "adventure_run_step_order_min" in str(exc.value)

    # Valid step with order >= 1
    step = AdventureRunStep.objects.create(
        run=run,
        order=1,
        prompt_text="Test",
        choice_label="Test",
    )
    assert step.order == 1


def test_downtime_entry_constraints(db, action):
    """Test DowntimeEntry constraints."""
    # Create entry
    entry = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry",
        weight=1,
        coins=0,
        order=1,
    )
    assert entry.weight == 1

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


def test_downtime_result_constraints(db, action, character, outcome):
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
        character=character,
        action=action,
        entry=entry,
    )
    assert result.character == character

    # Plain entries (outcome=None) should be allowed
    plain_entry = DowntimeEntry.objects.create(
        action=action,
        label="Plain Entry",
        weight=1,
        coins=0,
        order=2,
        outcome=None,
    )
    assert plain_entry.outcome is None


def test_downtime_action_is_adventure(db, action):
    """Test that action correctly identifies as adventure."""
    # Action without prompts should not be adventure
    assert action.is_adventure() is False

    # Create root prompt
    AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )

    # Action should be adventure
    assert action.is_adventure() is True

    # Create non-root prompt
    AdventurePrompt.objects.create(
        action=action,
        text="Non-root Prompt",
        order=2,
        is_root=False,
    )

    # Action should still be adventure (has root prompt)
    assert action.is_adventure() is True


def test_downtime_entry_is_adventure(db, action, outcome):
    """Test that entry correctly identifies as adventure."""
    # Create root prompt to make action an adventure
    AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )

    # Create entry with outcome
    entry = DowntimeEntry.objects.create(
        action=action,
        label="Test Entry",
        weight=1,
        coins=0,
        order=1,
        outcome=outcome,
    )

    # Entry's action should be adventure (has root prompt)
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


def test_downtime_action_plain_entries(db, action):
    """Test that with_plain_entries method works correctly."""
    # Create root prompt
    AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )

    # Create plain entry (no outcome)
    plain_entry = DowntimeEntry.objects.create(
        action=action,
        label="Plain Entry",
        weight=1,
        coins=0,
        order=1,
        outcome=None,
    )

    # Create outcome entry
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
        order=2,
        outcome=outcome,
    )

    # with_plain_entries should return only plain entries
    plain_entries = list(action.with_plain_entries())
    assert len(plain_entries) == 1
    assert plain_entries[0].id == plain_entry.id
    assert plain_entries[0].outcome is None


def test_downtime_action_with_plain_and_outcome_entries(db, club):
    """Test action with both plain and outcome entries."""
    # Create action
    action = DowntimeAction.objects.create(
        club=club,
        name="Mixed Action",
        description="Test",
        cost=1,
    )

    # Create root prompt
    AdventurePrompt.objects.create(
        action=action,
        text="Root Prompt",
        order=1,
        is_root=True,
    )

    # Create outcome
    outcome = AdventureOutcome.objects.create(
        action=action,
        text="Outcome Text",
        weight=1,
        order=1,
    )

    # Create entry with outcome
    DowntimeEntry.objects.create(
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
    assert plain_entries[0].id == plain_entry.id

    # Action should be adventure (has root prompt)
    assert action.is_adventure() is True
