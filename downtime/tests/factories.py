"""Test factories for the adventure contract."""

from ..models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeAction,
    DowntimeEntry,
)


def make_adventure_prompt(club, action, text, order, is_root=False):
    """Create an AdventurePrompt."""
    return AdventurePrompt.objects.create(
        action=action,
        text=text,
        order=order,
        is_root=is_root,
    )


def make_adventure_choice(
    prompt,
    label="Choice",
    hint="",
    order=1,
    gate_kind="",
    gate_item=None,
    gate_tag=None,
    gate_ability="",
    gate_min=None,
    next_prompt=None,
    outcome=None,
):
    """Create an AdventureChoice."""
    return AdventureChoice.objects.create(
        prompt=prompt,
        label=label,
        hint=hint,
        order=order,
        gate_kind=gate_kind,
        gate_item=gate_item,
        gate_tag=gate_tag,
        gate_ability=gate_ability,
        gate_min=gate_min,
        next_prompt=next_prompt,
        outcome=outcome,
    )


def make_adventure_outcome(action, text="Outcome", weight=1, order=1):
    """Create an AdventureOutcome."""
    return AdventureOutcome.objects.create(
        action=action,
        text=text,
        weight=weight,
        order=order,
    )


def make_adventure_run(character, action, prompt, outcome=None):
    """Create an AdventureRun."""
    return AdventureRun.objects.create(
        character=character,
        action=action,
        current_prompt=prompt,
        result=outcome,
    )


def make_adventure_run_step(run, order, prompt_text="", choice_label="", outcome=None):
    """Create an AdventureRunStep."""
    return AdventureRunStep.objects.create(
        run=run,
        order=order,
        prompt_text=prompt_text,
        choice_label=choice_label,
    )


def make_downtime_action(club, name="Test Action", cost=1):
    """Create a DowntimeAction."""
    return DowntimeAction.objects.create(
        club=club,
        name=name,
        description="Test action",
        cost=cost,
    )


def make_downtime_entry(action, label="Entry", weight=1, coins=0, order=0, outcome=None):
    """Create a DowntimeEntry."""
    return DowntimeEntry.objects.create(
        action=action,
        label=label,
        weight=weight,
        coins=coins,
        order=order,
        outcome=outcome,
    )


def make_downtime_run_step(run, order, prompt_text="", choice_label="", outcome=None):
    """Create an AdventureRunStep."""
    return AdventureRunStep.objects.create(
        run=run,
        order=order,
        prompt_text=prompt_text,
        choice_label=choice_label,
    )
