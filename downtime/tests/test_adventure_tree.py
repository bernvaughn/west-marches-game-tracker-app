"""Tests for the adventure tree service."""

import pytest
from django.db import transaction

from accounts.models import Club, Membership, User
from downtime.adventure.tree import save_tree, tree_to_dict, validate_tree
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    DowntimeAction,
    DowntimeEntry,
)
from player_characters.models import Character


@pytest.mark.django_db
def test_validate_tree_valid_payload():
    """A minimal valid payload should pass validation."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test Adventure", cost=1)
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "You see a fork in the road.",
                    "choices": [
                        {
                            "label": "Take left path",
                            "goes_to": {"prompt": {"text": "A cave"}},
                        }
                    ],
                }
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert problems == [], f"Unexpected problems: {problems}"


@pytest.mark.django_db
def test_validate_tree_missing_ungated_choice():
    """A prompt without any ungated choice should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "You are faced with a choice.",
                    "choices": [
                        {
                            "label": "Do it",
                            "gate": {"item_id": 1},  # gated choice, no ungated choice
                        }
                    ],
                }
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert any("ungated choice" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_too_many_prompts():
    """More than 4 prompts in a path should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Create 5 prompts linked in a chain
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "Start",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 1"}},
                        }
                    ],
                },
                {
                    "text": "Step 1",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 2"}},
                        }
                    ],
                },
                {
                    "text": "Step 2",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 3"}},
                        }
                    ],
                },
                {
                    "text": "Step 3",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 4"}},
                        }
                    ],
                },
                {
                    "text": "Step 4",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 5"}},  # 5th prompt
                        }
                    ],
                },
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert any("more than" in p.lower() and "4" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_too_many_choices():
    """More than 6 choices in a prompt should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "One prompt",
                    "choices": [
                        {"label": f"Choice {i}", "goes_to": {"prompt": {"text": "dummy"}}}
                        for i in range(7)
                    ],
                }
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert any("more than" in p.lower() and "6" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_invalid_ability_gate():
    """Ability gate with min score out of range should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "Ability check",
                    "choices": [
                        {
                            "label": "Strong",
                            "gate": {
                                "kind": "ability",
                                "ability": "strength",
                                "min": 31,  # out of allowed 1-30
                            },
                        }
                    ],
                }
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert any("min score must be between" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_loop_detection():
    """A loop in the prompt graph should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Create a loop: A -> B -> A
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "A",
                    "is_root": True,
                    "choices": [
                        {
                            "label": "To B",
                            "goes_to": {"prompt": {"text": "B"}},
                        }
                    ],
                },
                {
                    "text": "B",
                    "choices": [
                        {
                            "label": "Back to A",
                            "goes_to": {"prompt": {"text": "A"}},
                        }
                    ],
                },
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert any("loop" in p.lower() for p in problems)


@pytest.mark.django_db
def test_validate_tree_empty_outcome_rejected():
    """An outcome with no entries should be rejected."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "Start",
                    "choices": [
                        {
                            "label": "Finish",
                            "goes_to": {"outcome": {"entries": []}},
                        }
                    ],
                }
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    assert any("no entries" in p.lower() for p in problems)


@pytest.mark.django_db
def test_validate_tree_one_call_lists_all_problems():
    """One validation call should collect all problems, not stop at first."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Multiple violations: too many prompts, too many choices, empty outcome, no ungated
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "Start",
                    "choices": [
                        {"label": f"Choice {i}", "goes_to": {"prompt": {"text": "dummy"}}}
                        for i in range(7)  # 7 choices > 6 max
                    ],
                },
                {
                    "text": "Step 1",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 2"}},
                        }
                    ],
                },
                {
                    "text": "Step 2",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 3"}},
                        }
                    ],
                },
                {
                    "text": "Step 3",
                    "choices": [
                        {
                            "label": "Next",
                            "goes_to": {"prompt": {"text": "Step 4"}},
                        }
                    ],
                },
                {
                    "text": "Step 4",
                    "choices": [
                        {
                            "label": "Finish",
                            "goes_to": {"outcome": {"entries": []}},  # empty outcome
                        }
                    ],
                },
                {
                    "text": "Step 5",  # 6th prompt > 4 max
                    "choices": [
                        {
                            "label": "End",
                            "gate": {"item_id": 1},  # all gated, no ungated
                        }
                    ],
                },
            ],
            "entries": [],
        }
    }
    problems = validate_tree(action, payload)
    # Should have multiple problems
    assert len(problems) >= 4
    # Check specific problems are present
    assert any("more than" in p.lower() and "4" in p for p in problems)  # too many prompts
    assert any("more than" in p.lower() and "6" in p for p in problems)  # too many choices
    assert any("no entries" in p.lower() for p in problems)  # empty outcome
    assert any("ungated choice" in p for p in problems)  # no ungated choice


@pytest.mark.django_db
def test_save_tree_basic_success():
    """save_tree should succeed on a valid payload without raising."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "Root prompt",
                    "choices": [
                        {
                            "label": "Go",
                            "goes_to": {"prompt": {"text": "Next"}},
                        }
                    ],
                },
                {
                    "text": "Next",
                    "choices": [
                        {
                            "label": "Finish",
                            "goes_to": {
                                "outcome": {
                                    "entries": [{"label": "Reward", "weight": 1, "coins": 10}]
                                }
                            },
                        }
                    ],
                },
            ],
            "entries": [],
        }
    }
    # This should not raise any exception
    with transaction.atomic():
        save_tree(action, payload)


@pytest.mark.django_db
def test_save_tree_unfinished_run_protection():
    """save_tree should refuse to delete a prompt used by an unfinished run."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)

    # First create a valid tree and save it
    payload = {
        "adventure": {
            "prompts": [
                {
                    "text": "Root",
                    "is_root": True,
                    "choices": [
                        {
                            "label": "Go",
                            "goes_to": {"prompt": {"text": "Next"}},
                        }
                    ],
                },
                {
                    "text": "Next",
                    "choices": [
                        {
                            "label": "Finish",
                            "goes_to": {
                                "outcome": {
                                    "entries": [{"label": "Reward", "weight": 1, "coins": 10}]
                                }
                            },
                        }
                    ],
                },
            ],
            "entries": [],
        }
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
        "adventure": {
            "prompts": [
                {
                    "text": "New Root",
                    "is_root": True,
                    "choices": [
                        {
                            "label": "Go",
                            "goes_to": {
                                "outcome": {
                                    "entries": [{"label": "Reward", "weight": 1, "coins": 10}]
                                }
                            },
                        }
                    ],
                },
            ],
            "entries": [],
        }
    }

    # This should raise ValidationError because the old root prompt is used by an unfinished run
    with pytest.raises(Exception) as exc_info:
        with transaction.atomic():
            save_tree(action, new_payload)

    assert "unfinished run" in str(exc_info.value).lower()


@pytest.mark.django_db
def test_tree_to_dict_serialization():
    """tree_to_dict should produce expected structure."""

    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(club=club_instance, name="Test", cost=1)
    # Create a simple tree
    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True, order=0)
    next_prompt = AdventurePrompt.objects.create(action=action, text="Next", order=1)
    AdventureChoice.objects.create(
        prompt=root,
        label="Go",
        order=0,
        next_prompt=next_prompt,
    )
    outcome = AdventureOutcome.objects.create(action=action)
    DowntimeEntry.objects.create(
        action=action, outcome=outcome, label="Entry 1", weight=1, coins=0, shown=True
    )
    result = tree_to_dict(action, include_secret=True)
    assert result is not None
    assert len(result["prompts"]) == 2
    assert result["prompts"][0]["text"] == "Root"
    assert len(result["prompts"][0]["choices"]) == 1
    assert result["prompts"][1]["text"] == "Next"
    assert len(result["entries"]) == 1
