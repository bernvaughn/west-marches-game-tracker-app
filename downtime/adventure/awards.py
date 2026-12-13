from dataclasses import dataclass
from typing import List, Optional
from downtime.adventure.gates import gate_state, OPEN, LOCKED, HIDDEN
from ledger.services import item_quantities


@dataclass
class AwardSummary:
    names: List[str]
    secret_count: int


def action_awards(action, character, *, holdings: Optional[dict] = None) -> AwardSummary:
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
        choices = list(prompt.choices.order_by('order'))
        for choice in choices:
            # Compute gate state for this choice
            choice_gate = gate_state(character, choice, holdings)
            # If choice leads to a next prompt, push it onto stack
            if choice.next_prompt is not None:
                stack.append(choice.next_prompt)
            # If choice leads to an outcome, process its entries
            if choice.outcome is not None:
                for entry in choice.outcome.entries.order_by('order'):
                    if entry.shown:
                        # Check if the choice's gate is locked
                        if choice_gate.state == LOCKED:
                            secret_count += 1
                        # Add label to names if not already present
                        if entry.label not in names:
                            names.append(entry.label)
    return AwardSummary(names=names, secret_count=secret_count)


def choice_awards(choice, character, *, holdings: Optional[dict] = None) -> AwardSummary:
    if holdings is None:
        holdings = item_quantities(character)
    
    # Stack for DFS traversal
    stack = []
    # If the choice leads to a next prompt, push it onto the stack
    if choice.next_prompt is not None:
        stack.append(choice.next_prompt)
    
    names = []
    secret_count = 0
    
    # Process the outcome entries of the choice (if any)
    if choice.outcome is not None:
        for entry in choice.outcome.entries.order_by('order'):
            if entry.shown:
                # Check if the choice's gate is locked
                if gate_state(character, choice, holdings).state == LOCKED:
                    secret_count += 1
                if entry.label not in names:
                    names.append(entry.label)
    
    # Process the stack
    while stack:
        prompt = stack.pop()
        # Get choices in order
        choices = list(prompt.choices.order_by('order'))
        for ch in choices:
            # Compute gate state for this choice
            ch_gate = gate_state(character, ch, holdings)
            # If this choice leads to a next prompt, push it
            if ch.next_prompt is not None:
                stack.append(ch.next_prompt)
            # If this choice leads to an outcome, process its entries
            if ch.outcome is not None:
                for entry in ch.outcome.entries.order_by('order'):
                    if entry.shown:
                        # Check if this choice's gate is locked
                        if ch_gate.state == LOCKED:
                            secret_count += 1
                        if entry.label not in names:
                            names.append(entry.label)
    return AwardSummary(names=names, secret_count=secret_count)