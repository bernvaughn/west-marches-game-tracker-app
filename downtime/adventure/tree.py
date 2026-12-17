"""Tree service for mini adventures.

Provides validation, transactional save, and serialization of adventure payloads.
"""

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import Club
from downtime.adventure.tree_validation import validate_keyed_tree
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    DowntimeAction,
    DowntimeEntry,
)

# Import models that may be referenced via FK
from items.models import ItemTag, tag_named


def validate_tree(context: Club | DowntimeAction, payload: Any) -> list[str]:
    """Validate a keyed tree payload.

    Args:
        context: Club (for pre-create validation) or DowntimeAction (for existing action).
        payload: The keyed payload with "prompts" list.

    Returns:
        A list of human-readable error strings. Empty list means success.
    """
    return validate_keyed_tree(context, payload)


def save_tree(action: DowntimeAction, payload: dict[str, Any]) -> None:
    """Validate and save a keyed adventure tree atomically.

    Args:
        action: The DowntimeAction to save the tree for.
        payload: The keyed payload with "prompts" list.

    Raises:
        ValidationError: If validation fails or protection rules are violated.
    """
    with transaction.atomic(using=action._state.db):
        DowntimeAction.objects.using(action._state.db).select_for_update().get(pk=action.pk)

        problems = validate_keyed_tree(action, payload)
        if problems:
            raise ValidationError("\n".join(problems))

        if action.entries.filter(outcome__isnull=True).exists():
            raise ValidationError(
                "Cannot convert this action to an adventure: it has plain reward entries. "
                "Remove them first."
            )

        prompts = payload["prompts"]
        existing_prompts = {
            p.id: p for p in AdventurePrompt.objects.using(action._state.db).filter(action=action)
        }
        existing_choices = {
            c.id: c
            for c in AdventureChoice.objects.using(action._state.db).filter(prompt__action=action)
        }
        existing_outcomes = {
            o.id: o for o in AdventureOutcome.objects.using(action._state.db).filter(action=action)
        }
        existing_entries = {
            e.id: e for e in DowntimeEntry.objects.using(action._state.db).filter(action=action)
        }

        retained_prompt_ids = {prompt["id"] for prompt in prompts if prompt.get("id")}
        choices_by_id = {
            choice["id"]: choice
            for prompt in prompts
            for choice in prompt["choices"]
            if choice.get("id")
        }
        prompts_to_delete = set(existing_prompts) - retained_prompt_ids
        choices_to_delete = set(existing_choices) - set(choices_by_id)
        if prompts_to_delete or choices_to_delete:
            _check_unfinished_runs(action, prompts_to_delete, choices_to_delete)

        AdventurePrompt.objects.using(action._state.db).filter(action=action, is_root=True).exclude(
            pk=prompts[0].get("id")
        ).update(is_root=False)

        prompt_key_to_id = {}
        for order_idx, prompt_data in enumerate(prompts):
            prompt_id = prompt_data.get("id")
            key = prompt_data["key"]
            text = prompt_data["text"]
            is_root = order_idx == 0

            if prompt_id:
                # Update existing prompt
                prompt = existing_prompts[prompt_id]
                prompt.text = text
                prompt.order = order_idx
                prompt.is_root = is_root
                prompt.save(using=action._state.db)
                prompt_key_to_id[key] = prompt_id
            else:
                # Create new prompt
                prompt = AdventurePrompt.objects.using(action._state.db).create(
                    action=action,
                    text=text,
                    order=order_idx,
                    is_root=is_root,
                )
                prompt_key_to_id[key] = prompt.id

        retained_outcome_ids = {
            choice["goes_to"]["outcome"]["id"]
            for prompt in prompts
            for choice in prompt["choices"]
            if choice["goes_to"].get("outcome", {}).get("id")
        }
        for choice_id, choice in existing_choices.items():
            if (
                choice.next_prompt_id not in retained_prompt_ids
                and choice.outcome_id not in retained_outcome_ids
            ):
                continue

            target = choices_by_id.get(choice_id, {}).get("goes_to", {})
            next_prompt_id = prompt_key_to_id.get(target.get("prompt"))
            outcome_id = target.get("outcome", {}).get("id")
            if (choice.next_prompt_id, choice.outcome_id) == (next_prompt_id, outcome_id):
                continue

            # Free retained targets before reassignment or the choice deletion signal.
            # A temporary outcome keeps the exactly-one-target constraint satisfied.
            choice.outcome = AdventureOutcome.objects.using(action._state.db).create(action=action)
            choice.next_prompt = None
            choice.save(using=action._state.db, update_fields=["outcome", "next_prompt"])

        saved_outcome_ids = set()
        for prompt_data in prompts:
            prompt_id = prompt_key_to_id[prompt_data["key"]]
            prompt = AdventurePrompt.objects.using(action._state.db).get(pk=prompt_id)

            for choice_idx, choice_data in enumerate(prompt_data.get("choices", [])):
                choice_id = choice_data.get("id")
                target = choice_data.get("goes_to", {})

                # Handle gate
                gate_kind = ""
                gate_item_id = None
                gate_tag_id = None
                gate_ability = ""
                gate_min = None

                gate_data = choice_data.get("gate")
                if gate_data:
                    if "item_id" in gate_data:
                        gate_kind = "item"
                        gate_item_id = gate_data["item_id"]
                    elif "tag" in gate_data:
                        gate_kind = "tag"
                        # Resolve tag name to ID
                        tags = tag_named(
                            ItemTag.objects.using(action._state.db).filter(club_id=action.club_id),
                            gate_data["tag"],
                        ).order_by("pk")
                        tag = tags.first()
                        if tag is None:
                            raise ItemTag.DoesNotExist(gate_data["tag"])
                        gate_tag_id = tag.id
                    elif "ability" in gate_data:
                        gate_kind = "ability"
                        gate_ability = gate_data["ability"]
                        gate_min = gate_data["min"]

                choice = existing_choices.get(choice_id)
                if choice_id and (choice is None or choice.prompt_id != prompt.id):
                    raise ValidationError(f"Choice {choice_id} does not belong to this prompt.")

                if "outcome" in target:
                    outcome_data = target["outcome"]
                    outcome_id = outcome_data.get("id")

                    if outcome_id:
                        # Retain existing outcome
                        outcome = existing_outcomes[outcome_id]
                        # Ensure it belongs to this action
                        if outcome.action_id != action.id:
                            raise ValidationError(
                                f"Outcome {outcome_id} belongs to a different action."
                            )
                    else:
                        # Create new outcome
                        outcome = AdventureOutcome.objects.using(action._state.db).create(
                            action=action
                        )
                    saved_outcome_ids.add(outcome.id)

                    # Upsert entries for this outcome
                    _upsert_entries(
                        action, outcome, outcome_data.get("entries", []), existing_entries
                    )

                    # Update or create choice pointing to this outcome
                    if choice:
                        choice.prompt = prompt
                        choice.label = choice_data["label"]
                        choice.hint = choice_data.get("hint", "")
                        choice.order = choice_idx
                        choice.gate_kind = gate_kind
                        choice.gate_item_id = gate_item_id
                        choice.gate_tag_id = gate_tag_id
                        choice.gate_ability = gate_ability
                        choice.gate_min = gate_min
                        choice.next_prompt = None
                        choice.outcome = outcome
                        choice.save(using=action._state.db)
                    else:
                        AdventureChoice.objects.using(action._state.db).create(
                            prompt=prompt,
                            label=choice_data["label"],
                            hint=choice_data.get("hint", ""),
                            order=choice_idx,
                            gate_kind=gate_kind,
                            gate_item_id=gate_item_id,
                            gate_tag_id=gate_tag_id,
                            gate_ability=gate_ability,
                            gate_min=gate_min,
                            next_prompt=None,
                            outcome=outcome,
                        )

                elif "prompt" in target:
                    target_key = target["prompt"]
                    target_prompt_id = prompt_key_to_id.get(target_key)
                    if not target_prompt_id:
                        raise ValidationError(
                            f"Choice '{choice_data['label']}' references unknown "
                            f"prompt key '{target_key}'."
                        )
                    target_prompt = AdventurePrompt.objects.using(action._state.db).get(
                        pk=target_prompt_id
                    )

                    # Update or create choice pointing to this prompt
                    if choice:
                        choice.prompt = prompt
                        choice.label = choice_data["label"]
                        choice.hint = choice_data.get("hint", "")
                        choice.order = choice_idx
                        choice.gate_kind = gate_kind
                        choice.gate_item_id = gate_item_id
                        choice.gate_tag_id = gate_tag_id
                        choice.gate_ability = gate_ability
                        choice.gate_min = gate_min
                        choice.next_prompt = target_prompt
                        choice.outcome = None
                        choice.save(using=action._state.db)
                    else:
                        AdventureChoice.objects.using(action._state.db).create(
                            prompt=prompt,
                            label=choice_data["label"],
                            hint=choice_data.get("hint", ""),
                            order=choice_idx,
                            gate_kind=gate_kind,
                            gate_item_id=gate_item_id,
                            gate_tag_id=gate_tag_id,
                            gate_ability=gate_ability,
                            gate_min=gate_min,
                            next_prompt=target_prompt,
                            outcome=None,
                        )

        if choices_to_delete:
            AdventureChoice.objects.using(action._state.db).filter(
                id__in=choices_to_delete
            ).delete()

        # Delete prompts not in payload
        if prompts_to_delete:
            AdventurePrompt.objects.using(action._state.db).filter(
                id__in=prompts_to_delete
            ).delete()

        # Remove omitted outcomes and any temporary outcomes left after reassignment.
        AdventureOutcome.objects.using(action._state.db).filter(action=action).exclude(
            pk__in=saved_outcome_ids
        ).delete()


def _check_unfinished_runs(
    action: DowntimeAction, prompt_ids: set[int], choice_ids: set[int]
) -> None:
    """Check for unfinished runs referencing the given prompts or choices.

    Args:
        action: The DowntimeAction.
        prompt_ids: Set of prompt IDs that would be deleted.
        choice_ids: Set of choice IDs that would be deleted.

    Raises:
        ValidationError: If any unfinished runs reference these rows.
    """
    run_ids = set()

    if prompt_ids:
        runs = (
            AdventureRun.objects.using(action._state.db)
            .filter(
                action=action,
                result__isnull=True,
                current_prompt_id__in=prompt_ids,
            )
            .values_list("id", flat=True)
        )
        run_ids.update(runs)

    if choice_ids:
        runs = (
            AdventureRun.objects.using(action._state.db)
            .filter(
                action=action,
                result__isnull=True,
                steps__choice_id__in=choice_ids,
            )
            .values_list("id", flat=True)
        )
        run_ids.update(runs)

    if run_ids:
        count = len(run_ids)
        raise ValidationError(
            f"Cannot delete: {count} unfinished run(s) reference the affected prompts or choices."
        )


def _upsert_entries(
    action: DowntimeAction,
    outcome: AdventureOutcome,
    entries_data: list[dict[str, Any]],
    existing_entries: dict[int, DowntimeEntry],
) -> None:
    """Upsert entries for an outcome, deleting omitted ones.

    Args:
        action: The parent action.
        outcome: The AdventureOutcome.
        entries_data: List of entry dicts from payload.
        existing_entries: Map of existing entry IDs to DowntimeEntry objects.
    """
    payload_entry_ids = set()

    for order_idx, entry_data in enumerate(entries_data):
        entry_id = entry_data.get("id")

        if entry_id:
            # Update existing entry
            entry = existing_entries.get(entry_id)
            if not entry or entry.action_id != action.id:
                raise ValidationError(f"Entry {entry_id} not found or belongs to different action.")
            if entry.outcome_id != outcome.id:
                raise ValidationError(f"Entry {entry_id} belongs to a different outcome.")

            entry.label = entry_data["label"]
            entry.weight = entry_data.get("weight", 1)
            entry.coins = entry_data.get("coins", 0)
            entry.shown = entry_data.get("shown", True)
            entry.flavour = entry_data.get("flavour", "")
            entry.order = order_idx
            entry.save(using=action._state.db)
            payload_entry_ids.add(entry_id)

            # Update items
            _upsert_entry_items(entry, entry_data.get("items", []))
        else:
            # Create new entry
            entry = DowntimeEntry.objects.using(action._state.db).create(
                action=action,
                outcome=outcome,
                label=entry_data["label"],
                weight=entry_data.get("weight", 1),
                coins=entry_data.get("coins", 0),
                shown=entry_data.get("shown", True),
                flavour=entry_data.get("flavour", ""),
                order=order_idx,
            )
            payload_entry_ids.add(entry.id)
            _upsert_entry_items(entry, entry_data.get("items", []))

    # Delete entries for this outcome that are not in payload
    existing_outcome_entry_ids = {
        e.id for e in existing_entries.values() if e.outcome_id == outcome.id
    }
    entries_to_delete = existing_outcome_entry_ids - payload_entry_ids
    if entries_to_delete:
        DowntimeEntry.objects.using(action._state.db).filter(id__in=entries_to_delete).delete()


def _upsert_entry_items(entry: DowntimeEntry, items_data: list[dict[str, Any]]) -> None:
    """Upsert items for an entry.

    Args:
        entry: The DowntimeEntry.
        items_data: List of item dicts from payload.
    """
    # Simple approach: delete all and recreate
    # Since items don't have stable IDs in the payload
    entry.items.using(entry._state.db).all().delete()

    for item_data in items_data:
        from downtime.models import DowntimeEntryItem

        DowntimeEntryItem.objects.using(entry._state.db).create(
            entry=entry,
            item_id=item_data["item_id"],
            quantity=item_data.get("quantity", 1),
        )


def clear_tree(action: DowntimeAction) -> None:
    """Clear the entire adventure tree for an action, preserving plain rewards.

    This is used for A64 undo to restore a plain action after an approved update
    adds an adventure. Applies the same unfinished-run protection as save_tree.

    Args:
        action: The DowntimeAction to clear.

    Raises:
        ValidationError: If unfinished runs reference any adventure rows.
    """
    # Check for unfinished runs
    prompt_ids = set(
        AdventurePrompt.objects.using(action._state.db)
        .filter(action=action)
        .values_list("id", flat=True)
    )
    choice_ids = set(
        AdventureChoice.objects.using(action._state.db)
        .filter(prompt__action=action)
        .values_list("id", flat=True)
    )

    if prompt_ids or choice_ids:
        _check_unfinished_runs(action, prompt_ids, choice_ids)

    with transaction.atomic(using=action._state.db):
        # Lock the action
        DowntimeAction.objects.using(action._state.db).select_for_update().get(pk=action.pk)

        # Delete all adventure-specific rows
        # Order matters due to foreign keys and signals
        # Choices must be deleted first (their signal deletes target prompts/outcomes)
        AdventureChoice.objects.using(action._state.db).filter(prompt__action=action).delete()

        # Delete remaining prompts (those not deleted by choice signals)
        AdventurePrompt.objects.using(action._state.db).filter(action=action).delete()

        # Delete outcomes
        AdventureOutcome.objects.using(action._state.db).filter(action=action).delete()

        # Delete entries linked to outcomes (plain entries are preserved)
        DowntimeEntry.objects.using(action._state.db).filter(
            action=action, outcome__isnull=False
        ).delete()

        # Note: plain entries (outcome__isnull=True) are preserved


def tree_to_dict(action: DowntimeAction, include_secret: bool = True) -> dict[str, Any] | None:
    """Serialize the adventure tree to a keyed dict.

    Args:
        action: The DowntimeAction instance.
        include_secret: If False, secret entries (shown=False) are omitted entirely.

    Returns:
        Dict with "prompts" list (root first, then by order), or None if not an adventure.
    """
    if not action.is_adventure:
        return None

    # Load all data with prefetching
    prompts = list(
        AdventurePrompt.objects.using(action._state.db)
        .filter(action=action)
        .order_by("order", "id")
        .prefetch_related(
            "choices__next_prompt",
            "choices__outcome__entries__items__item",
        )
    )

    if not prompts:
        return None

    # Build prompt_id -> key mapping (stable keys from stored IDs)
    prompt_key_map = {p.id: f"prompt_{p.id}" for p in prompts}

    # Build outcome_id -> entries list
    outcome_entries_map = {}
    for outcome in AdventureOutcome.objects.using(action._state.db).filter(action=action):
        entries = list(
            DowntimeEntry.objects.using(action._state.db)
            .filter(action=action, outcome=outcome)
            .order_by("order", "id")
            .prefetch_related("items__item")
        )
        outcome_entries_map[outcome.id] = entries

    # Serialize prompts in order: root first, then by order
    root_prompt = next((p for p in prompts if p.is_root), prompts[0])
    other_prompts = [p for p in prompts if p != root_prompt]
    ordered_prompts = [root_prompt] + other_prompts

    result_prompts = []
    for prompt in ordered_prompts:
        prompt_dict: dict[str, Any] = {
            "id": prompt.id,
            "key": prompt_key_map[prompt.id],
            "text": prompt.text,
            "is_root": prompt.is_root,
            "choices": [],
        }

        for choice in prompt.choices.order_by("order", "id"):
            choice_dict: dict[str, Any] = {
                "id": choice.id,
                "label": choice.label,
                "hint": choice.hint,
                "gate": None,
                "goes_to": None,
            }

            # Gate
            if choice.gate_kind:
                gate_dict = {}
                if choice.gate_kind == "item" and choice.gate_item_id:
                    gate_dict["item_id"] = choice.gate_item_id
                elif choice.gate_kind == "tag" and choice.gate_tag_id:
                    # Use canonical tag name
                    from items.models import ItemTag

                    tag = ItemTag.objects.using(action._state.db).get(pk=choice.gate_tag_id)
                    gate_dict["tag"] = tag.name
                elif choice.gate_kind == "ability" and choice.gate_ability and choice.gate_min:
                    gate_dict["ability"] = choice.gate_ability
                    gate_dict["min"] = choice.gate_min
                choice_dict["gate"] = gate_dict

            # Target
            if choice.next_prompt_id:
                choice_dict["goes_to"] = {"prompt": prompt_key_map[choice.next_prompt_id]}
            elif choice.outcome_id:
                outcome = choice.outcome
                entries_data = []
                for entry in outcome_entries_map.get(outcome.id, []):
                    if not include_secret and not entry.shown:
                        continue
                    entry_dict = {
                        "id": entry.id,
                        "label": entry.label,
                        "weight": entry.weight,
                        "coins": entry.coins,
                        "shown": entry.shown,
                        "items": [
                            {"item_id": item.item_id, "quantity": item.quantity}
                            for item in entry.items.all()
                        ],
                    }
                    if entry.flavour:
                        entry_dict["flavour"] = entry.flavour
                    entries_data.append(entry_dict)

                # Even if all entries are filtered out (secret-only outcome), keep the outcome
                choice_dict["goes_to"] = {"outcome": {"id": outcome.id, "entries": entries_data}}

            prompt_dict["choices"].append(choice_dict)

        result_prompts.append(prompt_dict)

    return {"prompts": result_prompts}
