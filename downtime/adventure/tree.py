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
from items.models import ItemTag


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
    # Validate the keyed payload first
    problems = validate_keyed_tree(action, payload)
    if problems:
        raise ValidationError("\n".join(problems))

    # Refuse to convert an action that has plain (outcome-less) reward entries
    if action.entries.filter(outcome__isnull=True).exists():
        raise ValidationError(
            "Cannot convert this action to an adventure: it has plain reward entries. "
            "Remove them first."
        )

    # Load existing rows for diffing
    existing_prompts = {
        p.id: p
        for p in AdventurePrompt.objects.using(action._state.db)
        .filter(action=action)
        .select_related("parent_choice")
    }
    existing_choices = {
        c.id: c
        for c in AdventureChoice.objects.using(action._state.db)
        .filter(prompt__action=action)
        .select_related("next_prompt", "outcome")
    }
    existing_outcomes = {
        o.id: o for o in AdventureOutcome.objects.using(action._state.db).filter(action=action)
    }
    existing_entries = {
        e.id: e for e in DowntimeEntry.objects.using(action._state.db).filter(action=action)
    }

    # Collect IDs from payload
    payload_prompt_ids = set()
    payload_choice_ids = set()
    payload_outcome_ids = set()
    payload_entry_ids = set()

    for prompt_data in payload.get("prompts", []):
        if prompt_data.get("id"):
            payload_prompt_ids.add(prompt_data["id"])
        for choice_data in prompt_data.get("choices", []):
            if choice_data.get("id"):
                payload_choice_ids.add(choice_data["id"])
            target = choice_data.get("goes_to", {})
            if "outcome" in target:
                outcome_data = target["outcome"]
                if outcome_data.get("id"):
                    payload_outcome_ids.add(outcome_data["id"])
                for entry_data in outcome_data.get("entries", []):
                    if entry_data.get("id"):
                        payload_entry_ids.add(entry_data["id"])

    # Check for unfinished runs referencing prompts or choices we might delete
    prompts_to_delete = set(existing_prompts.keys()) - payload_prompt_ids
    choices_to_delete = set(existing_choices.keys()) - payload_choice_ids

    if prompts_to_delete or choices_to_delete:
        _check_unfinished_runs(action, prompts_to_delete, choices_to_delete)

    # Perform the save in a single transaction
    with transaction.atomic(using=action._state.db):
        # Lock the action row
        DowntimeAction.objects.using(action._state.db).select_for_update().get(pk=action.pk)

        # Re-load rows in case they changed
        existing_prompts = {
            p.id: p
            for p in AdventurePrompt.objects.using(action._state.db)
            .filter(action=action)
            .select_related("parent_choice")
        }
        existing_choices = {
            c.id: c
            for c in AdventureChoice.objects.using(action._state.db)
            .filter(prompt__action=action)
            .select_related("next_prompt", "outcome")
        }
        existing_outcomes = {
            o.id: o for o in AdventureOutcome.objects.using(action._state.db).filter(action=action)
        }
        existing_entries = {
            e.id: e for e in DowntimeEntry.objects.using(action._state.db).filter(action=action)
        }

        # Build prompt key -> DB id mapping for retained prompts
        retained_prompt_keys = {}  # key -> prompt_id
        for prompt_data in payload.get("prompts", []):
            if prompt_data.get("id"):
                prompt_id = prompt_data["id"]
                key = prompt_data["key"]
                retained_prompt_keys[key] = prompt_id

        # Map for created prompts (key -> prompt_id)
        created_prompt_ids = {}

        # Demote old root if a different prompt is becoming root
        new_root_key = None
        for prompt_data in payload.get("prompts", []):
            if prompt_data.get("is_root"):
                new_root_key = prompt_data["key"]
                break

        if new_root_key:
            new_root_id = retained_prompt_keys.get(new_root_key) or created_prompt_ids.get(
                new_root_key
            )
            if new_root_id:
                # Demote any existing root that's not the new root
                AdventurePrompt.objects.using(action._state.db).filter(
                    action=action, is_root=True
                ).exclude(pk=new_root_id).update(is_root=False)

        # Upsert prompts
        for order_idx, prompt_data in enumerate(payload.get("prompts", [])):
            prompt_id = prompt_data.get("id")
            key = prompt_data["key"]
            text = prompt_data["text"]
            is_root = prompt_data.get("is_root", False)

            if prompt_id:
                # Update existing prompt
                prompt = existing_prompts[prompt_id]
                prompt.text = text
                prompt.order = order_idx
                prompt.is_root = is_root
                prompt.save(using=action._state.db)
                created_prompt_ids[key] = prompt_id
            else:
                # Create new prompt
                prompt = AdventurePrompt.objects.using(action._state.db).create(
                    action=action,
                    text=text,
                    order=order_idx,
                    is_root=is_root,
                )
                created_prompt_ids[key] = prompt.id

        # At this point, all prompts in the payload exist in DB with their IDs
        # Build complete key -> prompt_id map
        prompt_key_to_id = {**retained_prompt_keys, **created_prompt_ids}

        # First pass: collect all outcome IDs that will be retained from payload
        retained_outcome_ids = set()
        for prompt_data in payload.get("prompts", []):
            for choice_data in prompt_data.get("choices", []):
                target = choice_data.get("goes_to", {})
                if "outcome" in target:
                    outcome_id = target["outcome"].get("id")
                    if outcome_id:
                        retained_outcome_ids.add(outcome_id)

        # Move old choices with retained outcomes to temporary outcomes
        # This must happen before we create new choices pointing to those outcomes
        all_choice_ids = set(existing_choices.keys())
        payload_choice_ids = set()
        for prompt_data in payload.get("prompts", []):
            for choice_data in prompt_data.get("choices", []):
                if choice_data.get("id"):
                    payload_choice_ids.add(choice_data["id"])
        # Also include choices matched by index (we'll determine this per prompt)
        # For now, any choice not explicitly in payload by ID and on a prompt
        # being deleted will be deleted
        choices_to_delete = all_choice_ids - payload_choice_ids

        # For choices being deleted that have outcomes we want to retain,
        # move them to temporary outcomes first to avoid signal deleting the real outcomes
        if choices_to_delete:
            choices_with_retained_outcomes = AdventureChoice.objects.using(action._state.db).filter(
                id__in=choices_to_delete, outcome_id__in=retained_outcome_ids
            )
            for choice in choices_with_retained_outcomes:
                temp_outcome = AdventureOutcome.objects.using(action._state.db).create(
                    action=action
                )
                choice.outcome = temp_outcome
                choice.next_prompt = None
                choice.save(using=action._state.db)

        # Also handle choices being deleted that point to retained prompts
        # Move them to temporary prompts to avoid UNIQUE constraint on next_prompt
        retained_prompt_ids = set(prompt_key_to_id.values())
        if choices_to_delete:
            choices_with_retained_prompts = AdventureChoice.objects.using(action._state.db).filter(
                id__in=choices_to_delete, next_prompt_id__in=retained_prompt_ids
            )
            for choice in choices_with_retained_prompts:
                temp_prompt = AdventurePrompt.objects.using(action._state.db).create(
                    action=action,
                    text="__temp__",
                    order=9999,
                    is_root=False,
                )
                choice.next_prompt = temp_prompt
                choice.outcome = None
                choice.save(using=action._state.db)

        # Handle choices and their targets
        # All prompts exist now, so we can create choices with correct targets immediately

        # Track outcomes we create or retain
        outcome_key_to_id = {}  # (prompt_key, choice_index) -> outcome_id
        # Track which choice IDs are used from payload
        used_choice_ids = set()

        for prompt_data in payload.get("prompts", []):
            prompt_key = prompt_data["key"]
            prompt_id = prompt_key_to_id[prompt_key]
            prompt = AdventurePrompt.objects.using(action._state.db).get(pk=prompt_id)

            # Get existing choices for this prompt, ordered by order
            existing_prompt_choices = list(
                AdventureChoice.objects.using(action._state.db)
                .filter(prompt=prompt)
                .order_by("order", "id")
            )

            for choice_idx, choice_data in enumerate(prompt_data.get("choices", [])):
                choice_id = choice_data.get("id")
                choice_key = (prompt_key, choice_idx)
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
                        tag = ItemTag.objects.using(action._state.db).get(
                            club_id=action.club_id, name__iexact=gate_data["tag"]
                        )
                        gate_tag_id = tag.id
                    elif "ability" in gate_data:
                        gate_kind = "ability"
                        gate_ability = gate_data["ability"]
                        gate_min = gate_data["min"]

                # Find or create the choice
                if choice_id:
                    # Explicit ID provided
                    if choice_id in used_choice_ids:
                        raise ValidationError(f"Choice ID {choice_id} used multiple times.")
                    used_choice_ids.add(choice_id)
                    choice = existing_choices.get(choice_id)
                    if not choice:
                        raise ValidationError(f"Choice {choice_id} not found.")
                    if choice.prompt_id != prompt.id:
                        raise ValidationError(f"Choice {choice_id} belongs to a different prompt.")
                elif choice_idx < len(existing_prompt_choices):
                    # Match by index
                    choice = existing_prompt_choices[choice_idx]
                    used_choice_ids.add(choice.id)
                else:
                    # Create new choice
                    choice = None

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
                    outcome_key_to_id[choice_key] = outcome.id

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

        # Delete omitted rows
        # Delete choices not in payload (not in used_choice_ids)
        all_choice_ids = set(existing_choices.keys())
        choices_to_delete = all_choice_ids - used_choice_ids
        if choices_to_delete:
            AdventureChoice.objects.using(action._state.db).filter(
                id__in=choices_to_delete
            ).delete()

        # Delete prompts not in payload
        if prompts_to_delete:
            AdventurePrompt.objects.using(action._state.db).filter(
                id__in=prompts_to_delete
            ).delete()

        # Delete outcomes not referenced by any choice
        retained_outcome_ids = set(outcome_key_to_id.values())
        all_outcome_ids = set(existing_outcomes.keys())
        # Also include newly created outcomes
        all_outcome_ids.update(
            o.id for o in AdventureOutcome.objects.using(action._state.db).filter(action=action)
        )
        outcomes_to_delete = all_outcome_ids - retained_outcome_ids
        if outcomes_to_delete:
            AdventureOutcome.objects.using(action._state.db).filter(
                id__in=outcomes_to_delete
            ).delete()

        # Delete entries not in payload (for retained outcomes)
        # Entries are handled in _upsert_entries which deletes omitted ones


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
                target_prompt = choice.next_prompt
                choice_dict["goes_to"] = {"prompt": {"key": prompt_key_map[target_prompt.id]}}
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
                    entries_data.append(entry_dict)

                # Even if all entries are filtered out (secret-only outcome), keep the outcome
                choice_dict["goes_to"] = {"outcome": {"id": outcome.id, "entries": entries_data}}

            prompt_dict["choices"].append(choice_dict)

        result_prompts.append(prompt_dict)

    return {"prompts": result_prompts}
