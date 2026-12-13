import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from agent_access.mcp.limits import MAX_ENTRIES
from downtime.adventure import limits
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeResult,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("D13")]


def test_factory_builds_linked_tree_and_entry_defaults(action, character, make_adventure):
    root = make_adventure(
        action,
        {
            "text": "Tracks split",
            "choices": [
                {
                    "label": "Follow",
                    "goes_to": {
                        "prompt": {
                            "text": "A ford",
                            "choices": [
                                {
                                    "label": "Cross",
                                    "goes_to": {
                                        "outcome": {
                                            "entries": [{"label": "Pelts"}],
                                        }
                                    },
                                }
                            ],
                        }
                    },
                }
            ],
        },
    )
    child = root.choices.get().next_prompt
    ending = child.choices.get()
    entry = ending.outcome.entries.get()
    assert action.is_adventure
    assert child.parent_choice.prompt == root
    assert ending.outcome.choice == ending
    assert entry.action == action
    assert entry.shown
    assert DowntimeResult.objects.create(action=action, character=character, entry=entry).path == []
    assert not action.plain_entries().exists()
    assert limits.MAX_ENTRIES_PER_OUTCOME == MAX_ENTRIES


def test_second_root_is_rejected(action):
    AdventurePrompt.objects.create(action=action, text="Root", is_root=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        AdventurePrompt.objects.create(action=action, text="Other root", is_root=True)


@pytest.mark.parametrize("targets", ["none", "both"])
def test_choice_needs_exactly_one_target(action, targets):
    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True)
    fields = {}
    if targets == "both":
        fields = {
            "next_prompt": AdventurePrompt.objects.create(action=action, text="Child"),
            "outcome": AdventureOutcome.objects.create(action=action),
        }
    with pytest.raises(IntegrityError), transaction.atomic():
        AdventureChoice.objects.create(prompt=root, label="Pick", **fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"gate_kind": "item"},
        {"gate_kind": "tag"},
        {"gate_kind": "ability", "gate_ability": "wisdom"},
        {"gate_kind": "ability", "gate_ability": "wisdom", "gate_min": 0},
        {"gate_kind": "ability", "gate_ability": "wisdom", "gate_min": 31},
        {"gate_kind": "ability", "gate_ability": "luck", "gate_min": 12},
        {"gate_ability": "wisdom"},
    ],
)
def test_gate_fields_must_match_kind(action, fields):
    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True)
    outcome = AdventureOutcome.objects.create(action=action)
    with pytest.raises(IntegrityError), transaction.atomic():
        AdventureChoice.objects.create(prompt=root, label="Pick", outcome=outcome, **fields)


@pytest.mark.story("D17")
def test_finished_run_makes_room_for_new_run(action, character):
    root = AdventurePrompt.objects.create(action=action, text="Root", is_root=True)
    run = AdventureRun.objects.create(action=action, character=character, current_prompt=root)
    with pytest.raises(IntegrityError), transaction.atomic():
        AdventureRun.objects.create(action=action, character=character, current_prompt=root)

    run.result = DowntimeResult.objects.create(action=action, character=character)
    run.current_prompt = None
    run.save()
    AdventureRun.objects.create(action=action, character=character, current_prompt=root)


def test_deleting_choice_cleans_subtree_and_preserves_snapshots(action, character, make_adventure):
    root = make_adventure(
        action,
        {
            "text": "Root",
            "choices": [
                {
                    "label": "Go",
                    "goes_to": {
                        "prompt": {
                            "text": "Child",
                            "choices": [
                                {
                                    "label": "Finish",
                                    "goes_to": {
                                        "outcome": {
                                            "entries": [
                                                {"label": "Reward"},
                                            ]
                                        }
                                    },
                                }
                            ],
                        }
                    },
                }
            ],
        },
    )
    choice = root.choices.get()
    child = choice.next_prompt
    run = AdventureRun.objects.create(action=action, character=character, current_prompt=child)
    step = AdventureRunStep.objects.create(
        run=run, order=0, prompt=root, choice=choice, prompt_text="Root", choice_label="Go"
    )
    with pytest.raises(ProtectedError), transaction.atomic():
        choice.delete()
    assert root.choices.filter(pk=choice.pk).exists()
    assert action.outcomes.exists()

    run.current_prompt = root
    run.save(update_fields=["current_prompt"])
    choice.delete()
    assert list(action.prompts.all()) == [root]
    assert not action.outcomes.exists()
    assert not action.entries.exists()
    step.refresh_from_db()
    assert step.choice is None
    assert (step.prompt_text, step.choice_label) == ("Root", "Go")
