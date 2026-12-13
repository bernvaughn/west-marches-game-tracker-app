"""Build adventure trees directly with the ORM for tests."""

from django.db import transaction

from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    DowntimeEntry,
    DowntimeEntryItem,
)
from items.models import ItemTag


@transaction.atomic
def make_adventure(action, tree):
    """Create a nested prompt tree and return its root."""

    def make_prompt(data, order=0, *, is_root=False):
        prompt = AdventurePrompt.objects.create(
            action=action, text=data["text"], order=order, is_root=is_root
        )
        for index, choice in enumerate(data.get("choices", [])):
            target = choice["goes_to"]
            if "prompt" in target:
                target_fields = {"next_prompt": make_prompt(target["prompt"], index)}
            else:
                target_fields = {"outcome": make_outcome(target["outcome"])}
            AdventureChoice.objects.create(
                prompt=prompt,
                label=choice["label"],
                hint=choice.get("hint", ""),
                order=index,
                **target_fields,
                **gate_fields(choice.get("gate") or {}),
            )
        return prompt

    def make_outcome(data):
        outcome = AdventureOutcome.objects.create(action=action)
        for index, row in enumerate(data.get("entries", [])):
            fields = {"order": index, **row}
            items = fields.pop("items", [])
            entry = DowntimeEntry.objects.create(action=action, outcome=outcome, **fields)
            for item in items:
                DowntimeEntryItem.objects.create(entry=entry, **item)
        return outcome

    def gate_fields(gate):
        if "item_id" in gate:
            return {"gate_kind": "item", "gate_item_id": gate["item_id"]}
        if "tag" in gate:
            tag = gate["tag"]
            if isinstance(tag, str):
                tag = ItemTag.objects.get(club=action.club, name=tag)
            return {"gate_kind": "tag", "gate_tag": tag}
        if "ability" in gate:
            return {
                "gate_kind": "ability",
                "gate_ability": gate["ability"],
                "gate_min": gate["min"],
            }
        return gate

    return make_prompt(tree, is_root=True)
