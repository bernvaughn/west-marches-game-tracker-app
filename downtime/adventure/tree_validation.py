"""Read-only validation of the keyed adventure payload."""

from collections import defaultdict
from typing import Any, cast

from django.db import router
from django.db.models import CharField

from accounts.models import Club
from agent_access.mcp.limits import MAX_ENTRY_ITEMS, MAX_INT
from downtime.adventure.limits import (
    GATE_MAX,
    GATE_MIN,
    MAX_CHOICES_PER_PROMPT,
    MAX_ENTRIES_PER_OUTCOME,
    MAX_PROMPTS_PER_PATH,
)
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    DowntimeAction,
    DowntimeEntry,
)
from items.models import Item, ItemTag, tag_named
from player_characters.models import ABILITIES

ABILITY_NAMES = {name for name, _, _ in ABILITIES}
ID_SCOPES = {
    AdventurePrompt: ("action_id",),
    AdventureChoice: ("prompt__action_id",),
    AdventureOutcome: ("action_id",),
    DowntimeEntry: ("action_id", "outcome__action_id"),
}


def validate_keyed_tree(context: Club | DowntimeAction, payload: Any) -> list[str]:
    """Collect field and graph problems without making changes to the database."""
    if not isinstance(payload, dict):
        return ["payload: must be an object."]
    prompts = payload.get("prompts")
    if not isinstance(prompts, list) or not prompts:
        return ["prompts: must be a nonempty list."]
    validator = _TreeValidator(context)
    validator.validate_prompts(prompts)
    return validator.problems


class _TreeValidator:
    def __init__(self, context: Club | DowntimeAction):
        self.db = context._state.db or router.db_for_read(type(context), instance=context)
        if isinstance(context, Club):
            self.club_id = context.pk
            self.action_id = None
        else:
            self.club_id = context.club_id  # pyright: ignore[reportAttributeAccessIssue]
            self.action_id = context.pk if not context._state.adding else None
        self.problems: list[str] = []
        self.ids = defaultdict(set)
        self.keys = defaultdict(list)
        self.edges = defaultdict(list)

    def problem(self, path, message):
        self.problems.append(f"{path}: {message}")

    def object(self, value, path):
        if isinstance(value, dict):
            return True
        self.problem(path, "must be an object.")
        return False

    def rows(self, value, path, minimum, maximum):
        if not isinstance(value, list):
            self.problem(path, "must be a list.")
            return []
        if not minimum <= len(value) <= maximum:
            self.problem(path, f"must contain {minimum} to {maximum} rows.")
        return enumerate(value)

    def text(self, value, path, *, required=True, maximum=None):
        if not isinstance(value, str) or (required and not value.strip()):
            self.problem(path, "must be nonblank text." if required else "must be text.")
            return False
        if "\x00" in value:
            self.problem(path, "must not contain a null character.")
            return False
        if maximum is not None and len(value) > maximum:
            self.problem(path, f"must be at most {maximum} characters.")
            return False
        return True

    def integer(self, value, path, minimum, maximum=None):
        if not isinstance(value, int) or isinstance(value, bool):
            self.problem(path, "must be a whole number.")
            return False
        if maximum is None:
            if value >= minimum:
                return True
            self.problem(path, f"must be at least {minimum}.")
            return False
        if minimum <= value <= maximum:
            return True
        self.problem(path, f"must be between {minimum} and {maximum}.")
        return False

    def stored_id(self, row, path, model):
        if "id" not in row:
            return
        path = f"{path}.id"
        value = row["id"]
        if not self.integer(value, path, 1):
            return
        if value in self.ids[model]:
            self.problem(path, "repeats a stored ID of the same type.")
            return
        self.ids[model].add(value)
        scope = dict.fromkeys(ID_SCOPES[model], self.action_id)
        if (
            self.action_id is None
            or not model.objects.using(self.db).filter(pk=value, **scope).exists()
        ):
            self.problem(path, "must identify a stored adventure row for this action.")

    def item_id(self, value, path):
        if (
            self.integer(value, path, 1)
            and not Item.objects.using(self.db).filter(pk=value, club_id=self.club_id).exists()
        ):
            self.problem(path, "must identify an item in this club.")

    def validate_prompts(self, prompts):
        prompt_rows = {}
        for index, prompt in enumerate(prompts):
            path = f"prompts[{index}]"
            if not self.object(prompt, path):
                continue
            prompt_rows[index] = prompt
            key = prompt.get("key")
            if self.text(key, f"{path}.key"):
                if self.keys[key]:
                    self.problem(f"{path}.key", "repeats a prompt key.")
                self.keys[key].append(index)

        for index, prompt in prompt_rows.items():
            path = f"prompts[{index}]"
            self.stored_id(prompt, path, AdventurePrompt)
            self.text(prompt.get("text"), f"{path}.text")
            self.validate_choices(prompt.get("choices"), path, index)

        self.validate_graph(prompt_rows)

    def validate_choices(self, choices, prompt_path, source):
        path = f"{prompt_path}.choices"
        has_ungated = False
        for index, choice in self.rows(choices, path, 1, MAX_CHOICES_PER_PROMPT):
            choice_path = f"{path}[{index}]"
            if not self.object(choice, choice_path):
                continue
            self.stored_id(choice, choice_path, AdventureChoice)
            self.text(
                choice.get("label"),
                f"{choice_path}.label",
                maximum=cast(CharField, AdventureChoice._meta.get_field("label")).max_length,
            )
            self.text(
                choice.get("hint", ""),
                f"{choice_path}.hint",
                required=False,
                maximum=cast(CharField, AdventureChoice._meta.get_field("hint")).max_length,
            )
            gate = choice.get("gate")
            if gate is None:
                has_ungated = True
            else:
                self.validate_gate(gate, f"{choice_path}.gate")
            self.validate_target(choice.get("goes_to"), f"{choice_path}.goes_to", source)
        if isinstance(choices, list) and choices and not has_ungated:
            self.problem(path, "must include at least one ungated choice.")

    def validate_gate(self, gate, path):
        if not self.object(gate, path):
            return
        if set(gate) not in ({"item_id"}, {"tag"}, {"ability", "min"}):
            self.problem(path, "must contain only item_id, tag, or ability and min.")
        if "item_id" in gate:
            self.item_id(gate["item_id"], f"{path}.item_id")
        if "tag" in gate:
            tag_path = f"{path}.tag"
            if (
                self.text(gate["tag"], tag_path)
                and not tag_named(
                    ItemTag.objects.using(self.db).filter(club_id=self.club_id), gate["tag"]
                ).exists()
            ):
                self.problem(tag_path, "must name a tag in this club.")
        if "ability" in gate or "min" in gate:
            ability = gate.get("ability")
            if not isinstance(ability, str) or ability not in ABILITY_NAMES:
                self.problem(f"{path}.ability", "must name a supported ability.")
            self.integer(gate.get("min"), f"{path}.min", GATE_MIN, GATE_MAX)

    def validate_target(self, target, path, source):
        if not self.object(target, path):
            return
        if set(target) not in ({"prompt"}, {"outcome"}):
            self.problem(path, "must contain exactly one target, prompt or outcome.")
        if "prompt" in target:
            key = target["prompt"]
            prompt_path = f"{path}.prompt"
            if self.text(key, prompt_path):
                destinations = self.keys.get(key, [])
                if len(destinations) == 1:
                    self.edges[source].append((destinations[0], prompt_path))
                elif destinations:
                    self.problem(prompt_path, "references an ambiguous prompt key.")
                else:
                    self.problem(prompt_path, "references an unknown prompt key.")
        if "outcome" in target:
            self.validate_outcome(target["outcome"], f"{path}.outcome")

    def validate_outcome(self, outcome, path):
        if not self.object(outcome, path):
            return
        self.stored_id(outcome, path, AdventureOutcome)
        for index, entry in self.rows(
            outcome.get("entries"), f"{path}.entries", 1, MAX_ENTRIES_PER_OUTCOME
        ):
            self.validate_entry(entry, f"{path}.entries[{index}]")

    def validate_entry(self, entry, path):
        if not self.object(entry, path):
            return
        self.stored_id(entry, path, DowntimeEntry)
        self.text(
            entry.get("label"),
            f"{path}.label",
            maximum=cast(CharField, DowntimeEntry._meta.get_field("label")).max_length,
        )
        self.integer(entry.get("weight", 1), f"{path}.weight", 1, MAX_INT)
        self.integer(entry.get("coins", 0), f"{path}.coins", 0, MAX_INT)
        self.text(
            entry.get("flavour", ""),
            f"{path}.flavour",
            required=False,
            maximum=cast(CharField, DowntimeEntry._meta.get_field("flavour")).max_length,
        )
        if not isinstance(entry.get("shown", True), bool):
            self.problem(f"{path}.shown", "must be a boolean.")
        for index, item in self.rows(entry.get("items", []), f"{path}.items", 0, MAX_ENTRY_ITEMS):
            item_path = f"{path}.items[{index}]"
            if self.object(item, item_path):
                self.item_id(item.get("item_id"), f"{item_path}.item_id")
                self.integer(item.get("quantity", 1), f"{item_path}.quantity", 1, MAX_INT)

    def validate_graph(self, prompts):
        incoming = set()
        for edges in self.edges.values():
            for target, path in edges:
                if target == 0:
                    self.problem(path, "must not link to the root prompt.")
                if target in incoming:
                    self.problem(path, "merges paths into a prompt with another incoming link.")
                incoming.add(target)

        visited = set()
        back_edges = set()
        if 0 in prompts:
            self.find_cycles(0, visited, back_edges)
            self.validate_depth(back_edges)
        reachable = visited.copy()
        for source in prompts:
            if source not in reachable:
                self.problem(f"prompts[{source}]", "is unreachable from the root prompt.")
            if source not in visited:
                self.find_cycles(source, visited, back_edges)

    def find_cycles(self, source, visited, back_edges):
        active = {source}
        visited.add(source)
        stack = [(source, iter(self.edges[source]))]
        while stack:
            node, edges = stack[-1]
            edge = next(edges, None)
            if edge is None:
                active.remove(node)
                stack.pop()
                continue
            target, path = edge
            if target in active:
                self.problem(path, "forms a loop in the prompt graph.")
                back_edges.add(path)
            elif target not in visited:
                active.add(target)
                visited.add(target)
                stack.append((target, iter(self.edges[target])))

    def validate_depth(self, back_edges):
        # Skip cycle-closing edges. Track depth per node so merges need only bounded work.
        pending = [(0, 1)]
        visited = set()
        too_deep = set()
        while pending:
            node, depth = pending.pop()
            if (node, depth) in visited:
                continue
            visited.add((node, depth))
            for target, path in self.edges[node]:
                if path in back_edges:
                    continue
                if depth < MAX_PROMPTS_PER_PATH:
                    pending.append((target, depth + 1))
                elif path not in too_deep:
                    self.problem(path, f"path exceeds {MAX_PROMPTS_PER_PATH} prompts.")
                    too_deep.add(path)
