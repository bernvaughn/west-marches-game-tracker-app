import random
from collections import defaultdict
from dataclasses import dataclass, field

from django.db.models import Prefetch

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


@dataclass
class AdventureTree:
    """Choices and outcome entries of several actions, loaded in fixed queries."""

    choices_by_prompt: dict = field(default_factory=lambda: defaultdict(list))
    root_by_action: dict = field(default_factory=dict)
    entries_by_outcome: dict = field(default_factory=dict)
    has_tag_gate: bool = False


def load_entries(actions) -> dict:
    """Load all entries of `actions` in two queries; return outcome pk -> entries.

    Also set `plain_entry_rows` on each action (entries that have no outcome).
    """
    from downtime.models import DowntimeEntry, DowntimeEntryItem

    entries = DowntimeEntry.objects.filter(action__in=actions).prefetch_related(
        Prefetch("items", DowntimeEntryItem.objects.select_related("item"))
    )
    plain = defaultdict(list)
    by_outcome = defaultdict(list)
    for entry in entries:
        if entry.outcome_id is None:
            plain[entry.action_id].append(entry)
        else:
            by_outcome[entry.outcome_id].append(entry)
    for action in actions:
        action.plain_entry_rows = plain.get(action.pk, [])
    return by_outcome


def load_trees(actions, entries_by_outcome=None) -> AdventureTree:
    """Load every choice of `actions` in one query."""
    from downtime.models import AdventureChoice

    tree = AdventureTree(entries_by_outcome=entries_by_outcome or {})
    choices = AdventureChoice.objects.filter(prompt__action__in=actions).select_related(
        "prompt", "gate_item", "gate_tag"
    )
    for choice in choices:
        tree.choices_by_prompt[choice.prompt_id].append(choice)
        if choice.prompt.is_root:
            tree.root_by_action[choice.prompt.action_id] = choice.prompt_id
        if choice.gate_kind == "tag":
            tree.has_tag_gate = True
    return tree


def _add_entries(entries, names, icons) -> int:
    """Add shown entries to names/icons; return the count of secret entries."""
    secret = 0
    for entry in entries:
        if entry.shown:
            if entry.label not in names:
                names.append(entry.label)
                icons.append(_entry_icon(entry))
        else:
            secret += 1
    return secret


def _outcome_entries(outcome):
    return outcome.entries.order_by("order").prefetch_related("items__item")


def loot_hints(summary: AwardSummary, seed, limit: int = 4) -> LootHints:
    icons = list(summary.icons)
    random.Random(str(seed)).shuffle(icons)
    shown = icons[:limit]
    total = len(summary.names) + summary.secret_count
    return LootHints(icons=shown, more=total - len(shown), total=total)


def action_awards(
    action, character, *, holdings: dict | None = None, tree=None, held_tag_ids=None
) -> AwardSummary:
    """List what the paths of an adventure can award.

    With `tree` from `load_trees`, the walk reads no rows.
    """
    if holdings is None:
        holdings = item_quantities(character)
    if tree is None:
        root_prompt = action.prompts.get(is_root=True)
        tree = load_trees([action], load_entries([action]))
        tree.root_by_action[action.pk] = root_prompt.pk
    root_id = tree.root_by_action.get(action.pk)

    names = []
    icons = []
    secret_count = 0
    stack = [] if root_id is None else [root_id]
    while stack:
        prompt_id = stack.pop()
        for choice in tree.choices_by_prompt.get(prompt_id, ()):
            if gate_state(character, choice, holdings, held_tag_ids=held_tag_ids).state == HIDDEN:
                continue
            if choice.next_prompt_id is not None:
                stack.append(choice.next_prompt_id)
            if choice.outcome_id is not None:
                entries = tree.entries_by_outcome.get(choice.outcome_id, ())
                secret_count += _add_entries(entries, names, icons)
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
        secret_count += _add_entries(_outcome_entries(choice.outcome), names, icons)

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
                secret_count += _add_entries(_outcome_entries(ch.outcome), names, icons)
    return AwardSummary(names=names, secret_count=secret_count, icons=icons)
