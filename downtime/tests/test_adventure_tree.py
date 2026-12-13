"""Tests for the adventure tree service."""

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import django_db

from downtime.adventure.tree import validate_tree, save_tree, tree_to_dict
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    DowntimeAction,
    DowntimeEntry,
)
from accounts.models import Club


@pytest.mark.django_db
def test_validate_tree_valid_payload():
    """A minimal valid payload should pass validation."""
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test Adventure", cost=1
    )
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
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test", cost=1
    )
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
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test", cost=1
    )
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
    assert any("more than" in p and "4" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_too_many_choices():
    """More than 6 choices in a prompt should be rejected."""
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test", cost=1
    )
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
    assert any("more than" in p and "6" in p for p in problems)


@pytest.mark.django_db
def test_validate_tree_invalid_ability_gate():
    """Ability gate with min score out of range should be rejected."""
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test", cost=1
    )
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
def test_save_tree_basic_success():
    """save_tree should succeed on a valid payload without raising."""
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test", cost=1
    )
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
                            "goes_to": {"outcome": {"entries": []}},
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


def test_tree_to_dict_serialization():
    """tree_to_dict should produce expected structure."""
    from accounts.models import Club
    club_instance = Club.objects.create(name="Test Club")
    action = DowntimeAction.objects.create(
        club=club_instance, name="Test", cost=1
    )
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
    DowntimeEntry.objects.create(action=action, outcome=outcome, label="Entry 1", weight=1, coins=0, shown=True)
    result = tree_to_dict(action, include_secret=True)
    assert result is not None
    assert len(result["prompts"]) == 2
    assert result["prompts"][0]["text"] == "Root"
    assert len(result["prompts"][0]["choices"]) == 1
    assert result["prompts"][1]["text"] == "Next"
    assert len(result["entries"]) == 1