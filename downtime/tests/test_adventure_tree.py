"""Tests for the adventure tree service."""

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import Club, Membership, User
from downtime.adventure.tree import clear_tree, save_tree, tree_to_dict, validate_tree
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeAction,
    DowntimeEntry,
)
from items.models import Item, ItemTag
from player_characters.models import Character


def _ending(**entry):
    return {"label": "Finish", "goes_to": {"outcome": {"entries": [{"label": "Prize", **entry}]}}}


def _prompt(key, *targets):
    choices = [{"label": "Continue", "goes_to": {"prompt": target}} for target in targets]
    return {"key": key, "text": "Which way?", "choices": choices or [_ending()]}


def _paths(problems):
    return {problem.split(": ", 1)[0] for problem in problems}


@pytest.mark.django_db
def test_validate_tree_valid_payload():
    """A minimal valid payload should pass validation."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test Adventure", cost=1)
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "You see a fork in the road.",
                "is_root": True,
                "choices": [
                    {
                        "label": "Take left path",
                        "goes_to": {"prompt": "cave"},
                    }
                ],
            },
            {
                "key": "cave",
                "text": "A cave",
                "choices": [
                    {
                        "label": "Enter",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Found gold", "weight": 1, "coins": 10}]
                            }
                        },
                    }
                ],
            },
        ]
    }
    problems = validate_tree(action, payload)
    assert problems == [], f"Unexpected problems: {problems}"


@pytest.mark.django_db
def test_validate_tree_missing_ungated_choice():
    """A prompt without any ungated choice should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "You are faced with a choice.",
                "is_root": True,
                "choices": [
                    {
                        "label": "Do it",
                        "gate": {"item_id": 1},  # gated choice, no ungated choice
                    }
                ],
            }
        ]
    }
    problems = validate_tree(action, payload)
    assert any("ungated choice" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_too_many_prompts():
    """More than 4 prompts in a path should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Create 5 prompts linked in a chain (exceeds MAX_PROMPTS_PER_PATH=4)
    payload = {
        "prompts": [
            {
                "key": "start",
                "text": "Start",
                "is_root": True,
                "choices": [{"label": "Next", "goes_to": {"prompt": "step1"}}],
            },
            {
                "key": "step1",
                "text": "Step 1",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step2"}}],
            },
            {
                "key": "step2",
                "text": "Step 2",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step3"}}],
            },
            {
                "key": "step3",
                "text": "Step 3",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step4"}}],
            },
            {
                "key": "step4",
                "text": "Step 4",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step5"}}],
            },
            {
                "key": "step5",
                "text": "Step 5",
                "choices": [
                    {"label": "End", "goes_to": {"outcome": {"entries": [{"label": "Done"}]}}}
                ],
            },
        ]
    }
    problems = validate_tree(action, payload)
    # Validator reports "path exceeds 4 prompts"
    assert any("exceeds 4 prompts" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_too_many_choices():
    """More than 6 choices in a prompt should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "One prompt",
                "is_root": True,
                "choices": [
                    {"label": f"Choice {i}", "goes_to": {"prompt": "dummy"}} for i in range(7)
                ],
            },
            {
                "key": "dummy",
                "text": "Dummy",
                "choices": [
                    {"label": "End", "goes_to": {"outcome": {"entries": [{"label": "Done"}]}}}
                ],
            },
        ]
    }
    problems = validate_tree(action, payload)
    # Validator reports "must contain 1 to 6 rows"
    assert any("1 to 6 rows" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_invalid_ability_gate():
    """Ability gate with min score out of range should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Ability check",
                "is_root": True,
                "choices": [
                    {
                        "label": "Strong",
                        "gate": {
                            "ability": "strength",
                            "min": 31,  # out of allowed 1-30
                        },
                        "goes_to": {"outcome": {"entries": [{"label": "Done"}]}},
                    }
                ],
            }
        ]
    }
    problems = validate_tree(action, payload)
    # Validator reports "must be between 1 and 30"
    assert any("between" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_loop_detection():
    """A loop in the prompt graph should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Create a loop: A -> B -> A
    payload = {
        "prompts": [
            {
                "key": "a",
                "text": "A",
                "is_root": True,
                "choices": [
                    {
                        "label": "To B",
                        "goes_to": {"prompt": "b"},
                    }
                ],
            },
            {
                "key": "b",
                "text": "B",
                "choices": [
                    {
                        "label": "Back to A",
                        "goes_to": {"prompt": "a"},
                    }
                ],
            },
        ]
    }
    problems = validate_tree(action, payload)
    assert any("loop" in p.lower() for p in problems)


@pytest.mark.django_db
def test_validate_tree_empty_outcome_rejected():
    """An outcome with no entries should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Start",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {"outcome": {"entries": []}},
                    }
                ],
            }
        ]
    }
    problems = validate_tree(action, payload)
    assert any("entries" in p.lower() for p in problems)


@pytest.mark.django_db
def test_validate_tree_one_call_lists_all_problems():
    """One validation call should collect all problems, not stop at first."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Multiple violations: too many prompts, too many choices, empty outcome, no ungated
    payload = {
        "prompts": [
            {
                "key": "start",
                "text": "Start",
                "is_root": True,
                "choices": [
                    {"label": f"Choice {i}", "goes_to": {"prompt": "dummy"}}
                    for i in range(7)  # 7 choices > 6 max
                ],
            },
            {
                "key": "dummy",
                "text": "Dummy",
                "choices": [
                    {"label": "End", "goes_to": {"outcome": {"entries": [{"label": "Done"}]}}}
                ],
            },
            {
                "key": "step1",
                "text": "Step 1",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step2"}}],
            },
            {
                "key": "step2",
                "text": "Step 2",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step3"}}],
            },
            {
                "key": "step3",
                "text": "Step 3",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step4"}}],
            },
            {
                "key": "step4",
                "text": "Step 4",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step5"}}],
            },
            {
                "key": "step5",
                "text": "Step 5",
                "choices": [{"label": "Next", "goes_to": {"prompt": "step6"}}],
            },
            {
                "key": "step6",
                "text": "Step 6",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {"outcome": {"entries": []}},  # empty outcome
                    }
                ],
            },
            {
                "key": "step7",
                "text": "Step 7",  # 7th prompt > 4 max
                "choices": [
                    {
                        "label": "End",
                        "gate": {"item_id": 1},  # all gated, no ungated
                        "goes_to": {"outcome": {"entries": [{"label": "Done"}]}},
                    }
                ],
            },
        ]
    }
    problems = validate_tree(action, payload)
    # Should have multiple problems
    assert len(problems) >= 4
    # Check specific problems are present (using validator's actual messages)
    assert any("1 to 6 rows" in p for p in problems)  # too many choices
    assert any("entries" in p.lower() for p in problems)  # empty outcome
    assert any("ungated choice" in p for p in problems)  # no ungated choice


@pytest.mark.django_db
def test_save_tree_basic_success():
    """save_tree should succeed on a valid payload without raising."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root prompt",
                "is_root": True,
                "choices": [
                    {
                        "label": "Go",
                        "goes_to": {"prompt": "next"},
                    }
                ],
            },
            {
                "key": "next",
                "text": "Next",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            },
        ]
    }
    # This should not raise any exception
    with transaction.atomic():
        save_tree(action, payload)

    # Verify the tree was saved
    assert action.is_adventure
    assert action.prompts.count() == 2
    assert AdventureChoice.objects.filter(prompt__action=action).count() == 2
    assert action.outcomes.count() == 1
    assert action.entries.filter(outcome__isnull=False).count() == 1


@pytest.mark.django_db
def test_save_tree_unfinished_run_protection():
    """save_tree should refuse to delete a prompt used by an unfinished run."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # First create a valid tree and save it
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Go",
                        "goes_to": {"prompt": "next"},
                    }
                ],
            },
            {
                "key": "next",
                "text": "Next",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            },
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    # Get the prompt IDs that were created
    prompts = list(action.prompts.all())
    assert len(prompts) >= 2
    root_prompt = prompts[0]

    # Create a user and membership for the character
    user = User.objects.create_user("test@example.com", password="pw", display_name="Test User")
    membership = Membership.objects.create(user=user, club=club_instance)

    # Create an unfinished run referencing the root prompt
    character = Character.objects.create(
        club=club_instance,
        owner=membership,
        name="Test Char",
        level=1,
        xp=0,
        strength=10,
        dexterity=10,
        constitution=10,
        intelligence=10,
        wisdom=10,
        charisma=10,
    )
    AdventureRun.objects.create(
        character=character,
        action=action,
        current_prompt=root_prompt,
        result=None,  # unfinished
    )

    # Now try to save a new payload that omits the root prompt (effectively deleting it)
    new_payload = {
        "prompts": [
            {
                "key": "new_root",
                "text": "New Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Go",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            },
        ]
    }

    # This should raise ValidationError because the old root prompt is used by an unfinished run
    with pytest.raises(Exception) as exc_info:
        with transaction.atomic():
            save_tree(action, new_payload)

    assert "unfinished run" in str(exc_info.value).lower()


@pytest.mark.django_db
def test_save_tree_retains_ids_and_order():
    """save_tree should preserve existing IDs and order when re-saving."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save initial tree
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Go",
                        "goes_to": {"prompt": "a"},
                    }
                ],
            },
            {
                "key": "a",
                "text": "A",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Reward A", "weight": 1, "coins": 10}]
                            }
                        },
                    }
                ],
            },
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    # Capture IDs
    root = action.prompts.get(is_root=True)
    prompt_a = action.prompts.exclude(is_root=True).first()
    choice_root = root.choices.first()
    # Root choice points to prompt_a, not an outcome
    choice_a = prompt_a.choices.first()
    outcome_a = choice_a.outcome
    entry_a = outcome_a.entries.first()

    # Re-save with same structure but modified text and added branch
    new_payload = {
        "prompts": [
            {
                "id": root.id,
                "key": "root",
                "text": "Root (updated)",
                "is_root": True,
                "choices": [
                    {
                        "id": choice_root.id,
                        "label": "Go to A",
                        "goes_to": {"prompt": "a"},
                    },
                    {
                        "label": "Go to B",
                        "goes_to": {"prompt": "b"},
                    },
                ],
            },
            {
                "id": prompt_a.id,
                "key": "a",
                "text": "A (updated)",
                "choices": [
                    {
                        "label": "Finish A",
                        "goes_to": {
                            "outcome": {
                                "id": outcome_a.id,
                                "entries": [
                                    {
                                        "id": entry_a.id,
                                        "label": "Reward A (updated)",
                                        "weight": 1,
                                        "coins": 10,
                                    }
                                ],
                            }
                        },
                    }
                ],
            },
            {
                "key": "b",
                "text": "B",
                "choices": [
                    {
                        "label": "Finish B",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Reward B", "weight": 1, "coins": 20}]
                            }
                        },
                    }
                ],
            },
        ]
    }
    with transaction.atomic():
        save_tree(action, new_payload)

    # Verify IDs preserved
    root.refresh_from_db()
    prompt_a.refresh_from_db()
    assert root.text == "Root (updated)"
    assert prompt_a.text == "A (updated)"
    assert action.prompts.count() == 3
    assert AdventureChoice.objects.filter(prompt__action=action).count() == 4
    assert action.outcomes.count() == 2

    # Verify new prompt B was created
    prompt_b = action.prompts.get(text="B")
    assert prompt_b is not None

    # Verify entry updated
    entry_a.refresh_from_db()
    assert entry_a.label == "Reward A (updated)"


@pytest.mark.django_db
def test_save_tree_swaps_choice_targets():
    """save_tree should handle swapping choice targets correctly."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save initial tree with two outcomes
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Path A",
                        "goes_to": {"prompt": "a"},
                    },
                    {
                        "label": "Path B",
                        "goes_to": {"prompt": "b"},
                    },
                ],
            },
            {
                "key": "a",
                "text": "A",
                "choices": [
                    {
                        "label": "Finish A",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Reward A", "weight": 1, "coins": 10}]
                            }
                        },
                    }
                ],
            },
            {
                "key": "b",
                "text": "B",
                "choices": [
                    {
                        "label": "Finish B",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Reward B", "weight": 1, "coins": 20}]
                            }
                        },
                    }
                ],
            },
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    # Capture IDs
    root = action.prompts.get(is_root=True)
    choice_a = root.choices.get(label="Path A")
    choice_b = root.choices.get(label="Path B")
    prompt_a = action.prompts.get(text="A")
    prompt_b = action.prompts.get(text="B")
    outcome_a = prompt_a.choices.first().outcome
    outcome_b = prompt_b.choices.first().outcome

    # Swap: choice A now goes to outcome B, choice B goes to outcome A
    # Remove intermediate prompts a and b
    new_payload = {
        "prompts": [
            {
                "id": root.id,
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "id": choice_a.id,
                        "label": "Path A",
                        "goes_to": {
                            "outcome": {
                                "id": outcome_b.id,
                                "entries": [{"label": "Reward B", "weight": 1, "coins": 20}],
                            }
                        },
                    },
                    {
                        "id": choice_b.id,
                        "label": "Path B",
                        "goes_to": {
                            "outcome": {
                                "id": outcome_a.id,
                                "entries": [{"label": "Reward A", "weight": 1, "coins": 10}],
                            }
                        },
                    },
                ],
            }
        ]
    }
    with transaction.atomic():
        save_tree(action, new_payload)

    # Verify targets swapped
    root.refresh_from_db()
    choice_a.refresh_from_db()
    choice_b.refresh_from_db()
    assert choice_a.outcome_id == outcome_b.id
    assert choice_b.outcome_id == outcome_a.id
    # Intermediate prompts should be deleted
    assert action.prompts.count() == 1


@pytest.mark.django_db
def test_save_tree_moves_retained_branch():
    """save_tree should handle moving a retained branch away from an omitted parent."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save initial tree: root -> a -> b -> outcome
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "To A",
                        "goes_to": {"prompt": "a"},
                    }
                ],
            },
            {
                "key": "a",
                "text": "A",
                "choices": [
                    {
                        "label": "To B",
                        "goes_to": {"prompt": "b"},
                    }
                ],
            },
            {
                "key": "b",
                "text": "B",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            },
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    prompt_b = action.prompts.get(text="B")
    outcome_b = prompt_b.choices.first().outcome
    root = action.prompts.get(is_root=True)

    # New tree: root directly to b (omit A)
    new_payload = {
        "prompts": [
            {
                "id": root.id,
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "To B",
                        "goes_to": {"prompt": "b"},
                    }
                ],
            },
            {
                "id": prompt_b.id,
                "key": "b",
                "text": "B",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {
                                "id": outcome_b.id,
                                "entries": [{"label": "Reward", "weight": 1, "coins": 10}],
                            }
                        },
                    }
                ],
            },
        ]
    }
    with transaction.atomic():
        save_tree(action, new_payload)

    # Verify A is gone, B is retained and linked to root
    assert action.prompts.count() == 2
    root = action.prompts.get(is_root=True)
    assert root.choices.first().next_prompt_id == prompt_b.id


@pytest.mark.django_db
def test_save_tree_refuses_plain_rewards_conversion():
    """save_tree should refuse to convert an action with plain reward entries."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Add a plain reward entry (no outcome)
    DowntimeEntry.objects.create(action=action, label="Plain reward", weight=1, coins=10)

    # Try to save an adventure tree
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Adventure reward", "weight": 1, "coins": 10}]
                            }
                        },
                    }
                ],
            }
        ]
    }

    with pytest.raises(ValidationError) as exc_info:
        with transaction.atomic():
            save_tree(action, payload)

    assert "plain reward entries" in str(exc_info.value).lower()


@pytest.mark.django_db
def test_clear_tree_preserves_plain_rewards():
    """clear_tree should remove adventure rows but keep plain rewards."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save an adventure tree
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Adventure reward", "weight": 1, "coins": 10}]
                            }
                        },
                    }
                ],
            }
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    # Add a plain reward
    plain_entry = DowntimeEntry.objects.create(
        action=action, label="Plain reward", weight=1, coins=5
    )

    assert action.is_adventure
    assert action.prompts.exists()
    assert action.entries.filter(outcome__isnull=False).exists()
    assert action.entries.filter(outcome__isnull=True).count() == 1

    # Clear the tree
    with transaction.atomic():
        clear_tree(action)

    # Verify adventure rows gone, plain reward preserved
    assert not action.is_adventure
    assert not action.prompts.exists()
    assert not AdventureChoice.objects.filter(prompt__action=action).exists()
    assert not action.outcomes.exists()
    assert not action.entries.filter(outcome__isnull=False).exists()
    assert action.entries.filter(outcome__isnull=True).count() == 1
    assert action.entries.get(outcome__isnull=True).id == plain_entry.id


@pytest.mark.django_db
def test_clear_tree_unfinished_run_protection():
    """clear_tree should refuse if unfinished runs reference adventure rows."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save an adventure tree
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {
                                "entries": [{"label": "Adventure reward", "weight": 1, "coins": 10}]
                            }
                        },
                    }
                ],
            }
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    root = action.prompts.get(is_root=True)

    # Create an unfinished run
    user = User.objects.create_user("test@example.com", password="pw", display_name="Test User")
    membership = Membership.objects.create(user=user, club=club_instance)
    character = Character.objects.create(
        club=club_instance,
        owner=membership,
        name="Test Char",
        level=1,
        xp=0,
        strength=10,
        dexterity=10,
        constitution=10,
        intelligence=10,
        wisdom=10,
        charisma=10,
    )
    AdventureRun.objects.create(
        character=character,
        action=action,
        current_prompt=root,
        result=None,
    )

    # Try to clear - should fail
    with pytest.raises(ValidationError) as exc_info:
        with transaction.atomic():
            clear_tree(action)

    assert "unfinished run" in str(exc_info.value).lower()


@pytest.mark.django_db
def test_tree_to_dict_serialization():
    """tree_to_dict should produce expected keyed structure."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Create a simple tree
    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True, order=0)
    next_prompt = AdventurePrompt.objects.create(action=action, text="Next", order=1)
    choice = AdventureChoice.objects.create(
        prompt=root,
        label="Go",
        order=0,
        next_prompt=next_prompt,
    )
    outcome = AdventureOutcome.objects.create(action=action)
    choice.next_prompt = next_prompt
    choice.outcome = None
    choice.save()

    AdventureChoice.objects.create(
        prompt=next_prompt,
        label="Finish",
        order=0,
        outcome=outcome,
    )
    DowntimeEntry.objects.create(
        action=action, outcome=outcome, label="Entry 1", weight=1, coins=0, shown=True
    )
    DowntimeEntry.objects.create(
        action=action, outcome=outcome, label="Secret Entry", weight=1, coins=0, shown=False
    )

    result = tree_to_dict(action, include_secret=True)
    assert result is not None
    assert "prompts" in result
    assert len(result["prompts"]) == 2
    # Root first
    assert result["prompts"][0]["text"] == "Root"
    assert result["prompts"][0]["is_root"] is True
    assert "key" in result["prompts"][0]
    assert len(result["prompts"][0]["choices"]) == 1
    assert result["prompts"][0]["choices"][0]["goes_to"]["prompt"] == result["prompts"][1]["key"]

    assert result["prompts"][1]["text"] == "Next"
    assert len(result["prompts"][1]["choices"]) == 1
    choice_dict = result["prompts"][1]["choices"][0]
    assert choice_dict["goes_to"]["outcome"]["id"] == outcome.id
    assert len(choice_dict["goes_to"]["outcome"]["entries"]) == 2

    # Test public read (exclude secret)
    result_public = tree_to_dict(action, include_secret=False)
    assert len(result_public["prompts"][1]["choices"][0]["goes_to"]["outcome"]["entries"]) == 1
    assert (
        result_public["prompts"][1]["choices"][0]["goes_to"]["outcome"]["entries"][0]["label"]
        == "Entry 1"
    )
    # Outcome still present even with zero visible entries
    assert "outcome" in result_public["prompts"][1]["choices"][0]["goes_to"]


@pytest.mark.django_db
def test_tree_to_dict_secret_only_outcome():
    """tree_to_dict with include_secret=False should keep outcome even if all entries are secret."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True, order=0)
    outcome = AdventureOutcome.objects.create(action=action)
    AdventureChoice.objects.create(
        prompt=root,
        label="Finish",
        order=0,
        outcome=outcome,
    )
    DowntimeEntry.objects.create(
        action=action, outcome=outcome, label="Secret", weight=1, coins=0, shown=False
    )

    result = tree_to_dict(action, include_secret=False)
    assert result is not None
    choice_dict = result["prompts"][0]["choices"][0]
    assert "outcome" in choice_dict["goes_to"]
    assert choice_dict["goes_to"]["outcome"]["id"] == outcome.id
    assert choice_dict["goes_to"]["outcome"]["entries"] == []


@pytest.mark.django_db
def test_save_tree_invalid_id_rejected():
    """save_tree should reject duplicate, stale, or foreign IDs."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    other_action = DowntimeAction.objects.create(club=club_instance, name="Other", cost=1)

    # Create a prompt in other_action
    other_prompt = AdventurePrompt.objects.create(action=other_action, text="Other", is_root=True)

    # Try to save with foreign prompt ID
    payload = {
        "prompts": [
            {
                "id": other_prompt.id,
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            }
        ]
    }

    with pytest.raises(ValidationError) as exc_info:
        with transaction.atomic():
            save_tree(action, payload)

    assert "different action" in str(
        exc_info.value
    ).lower() or "must identify a stored adventure row for this action" in str(exc_info.value)


@pytest.mark.django_db
def test_save_tree_duplicate_id_rejected():
    """save_tree should reject duplicate IDs in payload."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save initial tree
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            }
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    root = action.prompts.get(is_root=True)

    # Try to save with duplicate prompt ID
    new_payload = {
        "prompts": [
            {
                "id": root.id,
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            },
            {
                "id": root.id,  # duplicate!
                "key": "other",
                "text": "Other",
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            },
        ]
    }

    with pytest.raises(ValidationError) as exc_info:
        with transaction.atomic():
            save_tree(action, new_payload)

    assert "repeats" in str(exc_info.value).lower()


@pytest.mark.django_db
def test_save_tree_invalid_edit_leaves_tree_intact():
    """An invalid save should leave the previous tree intact."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # Save initial tree
    payload = {
        "prompts": [
            {
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "label": "Finish",
                        "goes_to": {
                            "outcome": {"entries": [{"label": "Reward", "weight": 1, "coins": 10}]}
                        },
                    }
                ],
            }
        ]
    }
    with transaction.atomic():
        save_tree(action, payload)

    root = action.prompts.get(is_root=True)
    original_choice = root.choices.first()
    original_outcome = original_choice.outcome
    original_entry = original_outcome.entries.first()

    # Try to save invalid payload (empty outcome)
    invalid_payload = {
        "prompts": [
            {
                "id": root.id,
                "key": "root",
                "text": "Root",
                "is_root": True,
                "choices": [
                    {
                        "id": original_choice.id,
                        "label": "Finish",
                        "goes_to": {"outcome": {"entries": []}},  # invalid - empty
                    }
                ],
            }
        ]
    }

    with pytest.raises(ValidationError):
        with transaction.atomic():
            save_tree(action, invalid_payload)

    # Verify tree is unchanged
    root.refresh_from_db()
    assert root.text == "Root"
    choice = root.choices.first()
    assert choice.id == original_choice.id
    assert choice.outcome_id == original_outcome.id
    entry = choice.outcome.entries.first()
    assert entry.id == original_entry.id
    assert entry.label == "Reward"


@pytest.mark.story("D13")
@pytest.mark.django_db
def test_keyed_tree_measures_each_path_and_uses_keys_for_repeated_text(club):
    payload = {
        "prompts": [
            _prompt("root", "a", "b"),
            _prompt("a", "c"),
            _prompt("b"),
            _prompt("c", "d"),
            _prompt("d"),
        ]
    }
    assert validate_tree(club, payload) == []


@pytest.mark.story("D14")
@pytest.mark.django_db
def test_keyed_tree_checks_catalogue_before_action_creation(club):
    item = Item.objects.create(club=club, name="Torch")
    ItemTag.objects.create(club=club, name="Light", retired=True)
    prompt = _prompt("root")
    prompt["choices"] += [
        {**_ending(items=[{"item_id": item.pk}], shown=False), "gate": {"tag": "lIgHt"}},
        {**_ending(), "gate": {"item_id": item.pk}},
        {**_ending(weight=2_147_483_647), "gate": {"ability": "strength", "min": 30}},
    ]
    payload = {"prompts": [prompt]}
    assert validate_tree(club, payload) == []
    assert validate_tree(DowntimeAction(club=club), payload) == []
    assert not DowntimeAction.objects.filter(club=club).exists()


@pytest.mark.story("D14")
@pytest.mark.django_db
def test_keyed_tree_checks_stored_ids_by_type_and_action(club):
    action = DowntimeAction.objects.create(club=club, name="Adventure", cost=1)
    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True)
    outcome = AdventureOutcome.objects.create(action=action)
    choice = AdventureChoice.objects.create(prompt=root, label="End", outcome=outcome)
    entry = DowntimeEntry.objects.create(action=action, outcome=outcome, label="Prize")
    plain_entry = DowntimeEntry.objects.create(action=action, label="Plain")
    ending = {"id": choice.pk, **_ending(id=entry.pk)}
    ending["goes_to"]["outcome"]["id"] = outcome.pk
    payload = {"prompts": [{**_prompt("root"), "id": root.pk, "choices": [ending]}]}
    assert validate_tree(action, payload) == []

    other_action = DowntimeAction.objects.create(club=club, name="Other", cost=1)
    path = "prompts[0].choices[0]"
    assert _paths(validate_tree(other_action, payload)) == {
        "prompts[0].id",
        f"{path}.id",
        f"{path}.goes_to.outcome.id",
        f"{path}.goes_to.outcome.entries[0].id",
    }

    second = _ending(id=plain_entry.pk)
    second["id"] = choice.pk
    payload["prompts"][0]["choices"].append(second)
    path = "prompts[0].choices[1]"
    assert _paths(validate_tree(action, payload)) == {
        f"{path}.id",
        f"{path}.goes_to.outcome.entries[0].id",
    }


@pytest.mark.story("D13")
@pytest.mark.django_db
def test_keyed_tree_reports_graph_problems_in_independent_branches(club):
    payload = {
        "prompts": [
            _prompt("root", "a", "e", "missing"),
            _prompt("a", "b"),
            _prompt("b", "c"),
            _prompt("c", "d"),
            _prompt("d"),
            _prompt("e", "root", "a"),
            _prompt("f", "g"),
            _prompt("g", "f"),
        ]
    }
    problems = validate_tree(club, payload)
    assert problems == validate_tree(club, payload)
    assert _paths(problems) == {
        "prompts[0].choices[2].goes_to.prompt",
        "prompts[2].choices[0].goes_to.prompt",
        "prompts[3].choices[0].goes_to.prompt",
        "prompts[5].choices[0].goes_to.prompt",
        "prompts[5].choices[1].goes_to.prompt",
        "prompts[6]",
        "prompts[7]",
        "prompts[7].choices[0].goes_to.prompt",
    }
    assert any("exceeds 4 prompts" in problem for problem in problems)
    assert sum("forms a loop" in problem for problem in problems) == 2


@pytest.mark.story("D14")
@pytest.mark.django_db
def test_keyed_tree_reports_all_fields_even_in_excess_rows(club):
    other_club = Club.objects.create(name="Other club")
    item = Item.objects.create(club=other_club, name="Other item")
    ItemTag.objects.create(club=other_club, name="Other tag")
    choice = _ending()
    choice.update(label=[], hint=10, gate={"item_id": item.pk})
    choice["goes_to"]["prompt"] = "missing"
    outcome = choice["goes_to"]["outcome"]
    outcome["entries"] *= 25
    outcome["entries"].append(
        {
            "label": "a" * 201,
            "shown": "yes",
            "coins": -1,
            "weight": True,
            "items": [{"item_id": item.pk, "quantity": 0}] + [None] * 20,
        }
    )
    tag_choice = {**_ending(), "gate": {"tag": "Other tag"}}
    prompt = {**_prompt("root"), "choices": [tag_choice] * 6 + [choice]}
    problems = validate_tree(club, {"prompts": [prompt]})
    path = "prompts[0].choices[6]"
    outcome_path = f"{path}.goes_to.outcome.entries"
    entry_path = f"{outcome_path}[25]"
    assert _paths(problems) >= {
        "prompts[0].choices",
        "prompts[0].choices[0].gate.tag",
        f"{path}.label",
        f"{path}.hint",
        f"{path}.gate.item_id",
        f"{path}.goes_to",
        f"{path}.goes_to.prompt",
        outcome_path,
        *(f"{entry_path}.{field}" for field in ("label", "shown", "coins", "weight", "items")),
        f"{entry_path}.items[0].item_id",
        f"{entry_path}.items[0].quantity",
        f"{entry_path}.items[20]",
    }
    assert any("ungated choice" in problem for problem in problems)
    assert any("0 to 20 rows" in problem for problem in problems)


@pytest.mark.story("D13")
@pytest.mark.django_db
def test_keyed_tree_reports_ambiguous_keys_and_empty_outcomes(club):
    root = _prompt("root", "duplicate")
    root["choices"].append({"label": "Finish", "goes_to": {"outcome": {"entries": []}}})
    problems = validate_tree(club, {"prompts": [root, _prompt("duplicate"), _prompt("duplicate")]})
    assert _paths(problems) == {
        "prompts[0].choices[0].goes_to.prompt",
        "prompts[0].choices[1].goes_to.outcome.entries",
        "prompts[1]",
        "prompts[2]",
        "prompts[2].key",
    }


@pytest.mark.story("D13")
@pytest.mark.parametrize("unfinished", [False, True])
def test_keyed_save_replaces_only_omitted_choice(club, character, unfinished):
    action = DowntimeAction.objects.create(club=club, name="Explore", cost=1)
    root = _prompt("root")
    root["is_root"] = True
    root["choices"] = [_ending() | {"label": "Drop"}, _ending() | {"label": "Keep"}]
    save_tree(action, {"prompts": [root]})

    before = tree_to_dict(action)
    root = before["prompts"][0]
    drop, keep = root["choices"]
    edited = {"prompts": [root | {"choices": [keep, _ending() | {"label": "Add"}]}]}
    assert validate_tree(action, edited) == []
    if unfinished:
        run = AdventureRun.objects.create(
            character=character, action=action, current_prompt_id=root["id"]
        )
        AdventureRunStep.objects.create(
            run=run,
            prompt_id=root["id"],
            choice_id=drop["id"],
            order=0,
            prompt_text=root["text"],
            choice_label=drop["label"],
        )
        with pytest.raises(ValidationError, match="1 unfinished run"):
            save_tree(action, edited)
        assert tree_to_dict(action) == before
        return

    save_tree(action, edited)

    retained, added = tree_to_dict(action)["prompts"][0]["choices"]
    assert retained == keep
    assert added["label"] == "Add"
    assert added["id"] not in {drop["id"], keep["id"]}
    assert not AdventureChoice.objects.filter(pk=drop["id"]).exists()


@pytest.mark.story("D13")
def test_keyed_save_swaps_retained_choices_outcomes(club):
    action = DowntimeAction.objects.create(club=club, name="Explore", cost=1)
    root = _prompt("root") | {
        "is_root": True,
        "choices": [_ending(coins=1), _ending(coins=2)],
    }
    save_tree(action, {"prompts": [root]})
    edited = tree_to_dict(action)
    first, second = edited["prompts"][0]["choices"]
    first["goes_to"], second["goes_to"] = second["goes_to"], first["goes_to"]
    assert validate_tree(action, edited) == []

    save_tree(action, edited)

    assert tree_to_dict(action) == edited
    assert AdventureOutcome.objects.filter(action=action).count() == 2


@pytest.mark.story("D13")
def test_keyed_read_resaves_two_prompts_with_secret_reward(club):
    action = DowntimeAction.objects.create(club=club, name="Explore", cost=1)
    root = _prompt("root", "child") | {"is_root": True}
    child = _prompt("child") | {"choices": [_ending(shown=False)]}
    save_tree(action, {"prompts": [root, child]})

    before = tree_to_dict(action, include_secret=True)
    assert validate_tree(action, before) == []
    reward = before["prompts"][1]["choices"][0]["goes_to"]["outcome"]["entries"][0]
    assert reward["shown"] is False

    save_tree(action, before)

    assert tree_to_dict(action, include_secret=True) == before


@pytest.mark.story("D13")
def test_keyed_save_uses_first_prompt_as_root_and_keeps_its_id(club):
    action = DowntimeAction.objects.create(club=club, name="Explore", cost=1)
    save_tree(action, {"prompts": [_prompt("root", "child"), _prompt("child")]})
    root_id = action.prompts.get(is_root=True).id
    edited = tree_to_dict(action)
    for prompt in edited["prompts"]:
        del prompt["is_root"]
    edited["prompts"][0]["text"] = "Explore again?"

    save_tree(action, edited)

    root = action.prompts.get(is_root=True)
    assert root.id == root_id
    assert root.text == "Explore again?"


@pytest.mark.story("D13")
def test_keyed_save_replaces_and_restores_root(club):
    action = DowntimeAction.objects.create(club=club, name="Explore", cost=1)
    save_tree(action, {"prompts": [_prompt("original") | {"is_root": True}]})
    before = tree_to_dict(action)
    original = before["prompts"][0]
    replacement = _prompt("replacement", original["key"]) | {"is_root": True}

    save_tree(action, {"prompts": [replacement, original | {"is_root": False}]})

    new_root = action.prompts.get(is_root=True)
    assert new_root.id != original["id"]
    assert new_root.choices.get().next_prompt_id == original["id"]

    save_tree(action, before)

    assert action.prompts.get(is_root=True).id == original["id"]
    assert tree_to_dict(action) == before
