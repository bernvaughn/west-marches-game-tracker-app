from dataclasses import dataclass

from downtime.adventure.gates import HIDDEN, gate_state
from ledger.services import item_quantities


@dataclass
class AwardSummary:
    names: list[str]
    secret_count: int


def action_awards(action, character, *, holdings: dict | None = None) -> AwardSummary:
    # Get root prompt
    root_prompt = action.prompts.get(is_root=True)
    if root_prompt is None:
        raise ValueError("Action must have a root prompt")

    # Compute holdings if not provided
    if holdings is None:
        holdings = item_quantities(character)

    # Stack for DFS traversal
    stack = [root_prompt]
    names = []
    secret_count = 0

    while stack:
        prompt = stack.pop()
        # Get choices in order
        choices = list(prompt.choices.order_by("order"))
        for choice in choices:
            # Compute gate state for this choice
            choice_gate = gate_state(character, choice, holdings)
            # Hidden choices contribute nothing
            if choice_gate.state == HIDDEN:
                continue
            # If choice leads to a next prompt, push it onto stack
            if choice.next_prompt is not None:
                stack.append(choice.next_prompt)
            # If choice leads to an outcome, process its entries
            if choice.outcome is not None:
                for entry in choice.outcome.entries.order_by("order"):
                    if entry.shown:
                        # Add label to names if not already present
                        if entry.label not in names:
                            names.append(entry.label)
                    else:
                        # Secret entry on a visible path (OPEN or LOCKED)
                        secret_count += 1
    return AwardSummary(names=names, secret_count=secret_count)


def choice_awards(choice, character, *, holdings: dict | None = None) -> AwardSummary:
    if holdings is None:
        holdings = item_quantities(character)

    # Check the gate state of this choice
    choice_gate = gate_state(character, choice, holdings)
    # Hidden choices show nothing
    if choice_gate.state == HIDDEN:
        return AwardSummary(names=[], secret_count=0)

    # Stack for DFS traversal
    stack = []
    # If the choice leads to a next prompt, push it onto the stack
    if choice.next_prompt is not None:
        stack.append(choice.next_prompt)

    names = []
    secret_count = 0

    # Process the outcome entries of the choice (if any)
    if choice.outcome is not None:
        for entry in choice.outcome.entries.order_by("order"):
            if entry.shown:
                if entry.label not in names:
                    names.append(entry.label)
            else:
                # Secret entry on a visible path (OPEN or LOCKED)
                secret_count += 1

    # Process the stack
    while stack:
        prompt = stack.pop()
        # Get choices in order
        choices = list(prompt.choices.order_by("order"))
        for ch in choices:
            # Compute gate state for this choice
            ch_gate = gate_state(character, ch, holdings)
            # Hidden choices contribute nothing
            if ch_gate.state == HIDDEN:
                continue
            # If this choice leads to a next prompt, push it
            if ch.next_prompt is not None:
                stack.append(ch.next_prompt)
            # If this choice leads to an outcome, process its entries
            if ch.outcome is not None:
                for entry in ch.outcome.entries.order_by("order"):
                    if entry.shown:
                        if entry.label not in names:
                            names.append(entry.label)
                    else:
                        # Secret entry on a visible path (OPEN or LOCKED)
                        secret_count += 1
    return AwardSummary(names=names, secret_count=secret_count)
