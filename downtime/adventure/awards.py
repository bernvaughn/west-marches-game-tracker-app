import random
from dataclasses import dataclass, field

from downtime.adventure.gates import HIDDEN, gate_state
from ledger.services import item_quantities


@dataclass
class AwardSummary:
    names: list[str]
    secret_count: int
    icons: list[str] = field(default_factory=list)


@dataclass
class LootHints:
    icons: list[str]
    more: int
    total: int


def _entry_icon(entry) -> str:
    for link in sorted(entry.items.all(), key=lambda link: link.pk):
        if link.item.symbol:
            return link.item.symbol
    return "💰" if entry.coins > 0 else "🎁"


def _add_entries(outcome, names, icons) -> int:
    """Add shown entries to names/icons; return the count of secret entries."""
    secret = 0
    entries = outcome.entries.order_by("order").prefetch_related("items__item")
    for entry in entries:
        if entry.shown:
            if entry.label not in names:
                names.append(entry.label)
                icons.append(_entry_icon(entry))
        else:
            secret += 1
    return secret


def loot_hints(summary: AwardSummary, seed, limit: int = 4) -> LootHints:
    icons = list(summary.icons)
    random.Random(str(seed)).shuffle(icons)
    shown = icons[:limit]
    total = len(summary.names) + summary.secret_count
    return LootHints(icons=shown, more=total - len(shown), total=total)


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
    icons = []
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
                secret_count += _add_entries(choice.outcome, names, icons)
    return AwardSummary(names=names, secret_count=secret_count, icons=icons)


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
    icons = []
    secret_count = 0

    # Process the outcome entries of the choice (if any)
    if choice.outcome is not None:
        secret_count += _add_entries(choice.outcome, names, icons)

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
                secret_count += _add_entries(ch.outcome, names, icons)
    return AwardSummary(names=names, secret_count=secret_count, icons=icons)
