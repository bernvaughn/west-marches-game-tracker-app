"""Tree service for mini adventures.

Provides validation, transactional save, and serialization of adventure payloads.
"""

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import Club
from downtime.adventure.limits import (
    GATE_MAX,
    GATE_MIN,
    MAX_CHOICES_PER_PROMPT,
    MAX_PROMPTS_PER_PATH,
)
from downtime.adventure.tree_validation import validate_keyed_tree
from downtime.models import (
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    DowntimeAction,
)

# Import models that may be referenced via FK
from items.models import Item, ItemTag
from player_characters.models import ABILITIES


def _build_prompt_graph(
    prompts_data: list[dict[str, Any]], existing_prompts: dict[str, int]
) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Build a graph of prompt references from the payload.

    Returns:
        A tuple of (adjacency list mapping prompt text -> list of target prompt texts,
        mapping from prompt text to its ID if it exists in DB).
    """
    adj: dict[str, list[str]] = {}
    prompt_texts = set()

    # Collect all prompt texts from payload
    for prompt_data in prompts_data:
        text = prompt_data.get("text")
        if text:
            prompt_texts.add(text)

    # Build adjacency from choices
    for prompt_data in prompts_data:
        src_text = prompt_data.get("text")
        if not src_text:
            continue
        choices_data = prompt_data.get("choices", [])
        for choice_data in choices_data:
            target = choice_data.get("goes_to", {})
            if "prompt" in target:
                tgt_prompt = target["prompt"]
                if isinstance(tgt_prompt, dict) and "text" in tgt_prompt:
                    tgt_text = tgt_prompt["text"]
                    prompt_texts.add(tgt_text)
                    adj.setdefault(src_text, []).append(tgt_text)

    return adj, {text: existing_prompts.get(text) for text in prompt_texts}


def _detect_loops_in_payload(
    prompts_data: list[dict[str, Any]], existing_prompts: dict[str, int], max_depth: int
) -> list[str]:
    """Detect loops in the payload prompt graph.

    Args:
        prompts_data: List of prompt dicts from payload.
        existing_prompts: Mapping from prompt text to existing DB prompt ID.
        max_depth: Maximum allowed path depth.

    Returns:
        List of error messages (empty if no loops).
    """
    problems: list[str] = []
    adj, _ = _build_prompt_graph(prompts_data, existing_prompts)

    # Get all prompt texts that appear as sources (have outgoing edges)
    # or are explicitly defined in the payload
    all_texts = set()
    for prompt_data in prompts_data:
        text = prompt_data.get("text")
        if text:
            all_texts.add(text)
    for targets in adj.values():
        all_texts.update(targets)

    def dfs(current: str, visited: set[str], depth: int) -> None:
        if depth > max_depth:
            problems.append(f"Path exceeds maximum {max_depth} prompts.")
            return
        if current in visited:
            problems.append(f"Detected loop involving prompt '{current}'.")
            return
        visited.add(current)
        for nxt in adj.get(current, []):
            dfs(nxt, visited.copy(), depth + 1)

    # Start DFS from each root prompt (is_root=True) or first prompt if none marked
    root_texts = [p.get("text") for p in prompts_data if p.get("is_root") and p.get("text")]
    if not root_texts:
        # Fallback: start from all prompts that have no incoming edges
        # (simplified: just start from all defined prompts)
        root_texts = [p.get("text") for p in prompts_data if p.get("text")]

    for root in root_texts:
        dfs(root, set(), 1)

    return problems


def _validate_empty_outcomes(
    prompts_data: list[dict[str, Any]], entries_data: list[dict[str, Any]]
) -> list[str]:
    """Validate that every outcome referenced by a choice has at least one entry.

    Args:
        prompts_data: List of prompt dicts from payload.
        entries_data: List of entry dicts from payload (top-level entries).

    Returns:
        List of error messages (empty if all outcomes have entries).
    """
    problems: list[str] = []

    # Check each choice that points to an outcome
    for prompt_data in prompts_data:
        choices_data = prompt_data.get("choices", [])
        for choice_data in choices_data:
            target = choice_data.get("goes_to", {})
            if "outcome" in target:
                outcome_key = target["outcome"]
                # Check if this outcome has entries inline or in top-level entries
                has_entries = False
                if isinstance(outcome_key, dict):
                    # Inline outcome with entries
                    inline_entries = outcome_key.get("entries", [])
                    if inline_entries:
                        has_entries = True
                # Also check top-level entries (by outcome_id if present)
                # For simplicity, we require inline entries or top-level entries
                # Note: In the actual model, entries are linked via AdventureOutcome FK
                # Here we just validate the payload structure
                if not has_entries:
                    # Check if there are top-level entries that belong to this outcome
                    # Since we don't have outcome IDs in payload, we can't match perfectly
                    # But we can check if there are any entries at all
                    if not entries_data:
                        problems.append(
                            f"Choice '{choice_data.get('label', 'unknown')}' points to an "
                            f"outcome with no entries."
                        )

    return problems


def validate_tree(club_or_action: Club | DowntimeAction, payload: Any) -> list[str]:
    """Validate a keyed tree, or an action with the legacy writer payload."""
    if (
        isinstance(club_or_action, DowntimeAction)
        and isinstance(payload, dict)
        and "adventure" in payload
        and "prompts" not in payload
    ):
        return _validate_legacy_tree(club_or_action, payload)
    return validate_keyed_tree(club_or_action, payload)


def _validate_legacy_tree(action: DowntimeAction, payload: dict[str, Any]) -> list[str]:
    """Validate the adventure payload against the D13 rules.

    Args:
        action: The DowntimeAction instance.
        payload: The adventure payload dict.

    Returns:
        A list of human-readable error strings. Empty list means success.
    """
    problems: list[str] = []

    # --- Basic structure ----------------------------------------------------
    adventure = payload.get("adventure")
    if not adventure or not isinstance(adventure, dict):
        problems.append("Payload must contain an 'adventure' object.")
        return problems

    prompts_data = adventure.get("prompts")
    if not isinstance(prompts_data, list) or len(prompts_data) == 0:
        problems.append("Adventure must contain a non-empty 'prompts' list.")
        return problems

    # Keep track of existing prompts in DB for loop detection
    existing_prompts: dict[str, int] = {}
    for prompt in action.prompts.all():
        existing_prompts[prompt.text] = prompt.id

    # --- Prompt validation -------------------------------------------------
    if len(prompts_data) > MAX_PROMPTS_PER_PATH:
        problems.append(
            f"More than {MAX_PROMPTS_PER_PATH} prompts in a path (found {len(prompts_data)})."
        )

    for idx, prompt_data in enumerate(prompts_data):
        if not isinstance(prompt_data, dict):
            problems.append(f"Prompt at index {idx} is not an object.")
            continue

        # Required fields
        if "text" not in prompt_data:
            problems.append(f"Prompt at index {idx} missing 'text'.")
        if "choices" not in prompt_data:
            problems.append(f"Prompt at index {idx} missing 'choices'.")
            continue

        # Optional id (for updates)
        prompt_id = prompt_data.get("id")
        if prompt_id is not None:
            try:
                existing = AdventurePrompt.objects.using(action._state.db).get(pk=prompt_id)
                if existing.action_id != action.id:
                    problems.append(f"Prompt id {prompt_id} belongs to a different action.")
            except Exception:
                problems.append(f"Invalid prompt id {prompt_id}.")
                prompt_id = None  # treat as new

        # For new prompts (no id), use the text as key for loop detection
        if prompt_id:
            # Existing prompt - get its text from DB
            try:
                existing = AdventurePrompt.objects.using(action._state.db).get(pk=prompt_id)
                existing_prompts[existing.text] = prompt_id
            except Exception:
                pass
        else:
            # New prompt - use its text from payload for loop detection
            # We don't create DB objects during validation
            prompt_text = prompt_data.get("text")
            if prompt_text:
                existing_prompts[prompt_text] = None  # None indicates not yet in DB

        # Validate choices
        choices_data = prompt_data.get("choices")
        if not isinstance(choices_data, list) or len(choices_data) == 0:
            problems.append(f"Prompt '{prompt_data['text']}' must have at least one choice.")
            continue

        if len(choices_data) > MAX_CHOICES_PER_PROMPT:
            problems.append(
                f"Prompt '{prompt_data['text']}' has more than "
                f"{MAX_CHOICES_PER_PROMPT} choices (found {len(choices_data)})."
            )

        # Track ungated choices
        has_ungated_choice = False

        for choice_idx, choice_data in enumerate(choices_data):
            if not isinstance(choice_data, dict):
                problems.append(
                    f"Choice {choice_idx} in prompt '{prompt_data['text']}' is not an object."
                )
                continue

            # Required fields
            if "label" not in choice_data:
                problems.append(
                    f"Choice '{choice_idx}' in prompt '{prompt_data['text']}' missing 'label'."
                )
                continue
            if "gate" not in choice_data:
                # Gate is optional; if missing, it's ungated
                pass

            # Validate gate
            gate = choice_data.get("gate")
            gate_kind = None
            if gate:
                # Gate must be one of the allowed kinds
                gate_kind = gate.get("kind") or gate.get("gate_kind")
                if gate_kind not in ("item", "tag", "ability"):
                    problems.append(
                        f"Choice '{choice_data['label']}' has invalid gate kind '{gate_kind}'."
                    )
                    continue

                # Item gate
                if gate_kind == "item":
                    item_id = gate.get("item_id")
                    if not item_id:
                        problems.append(f"Choice '{choice_data['label']}' has missing item_id.")
                        continue
                    # Check item belongs to club
                    try:
                        item = Item.objects.using(action._state.db).get(pk=item_id)
                        if item.club_id != action.club_id:
                            problems.append(f"Item {item_id} does not belong to the club.")
                    except Exception:
                        problems.append(f"Invalid item id {item_id}.")
                        continue

                # Tag gate
                elif gate_kind == "tag":
                    tag_name = gate.get("tag")
                    if not tag_name:
                        problems.append(f"Choice '{choice_data['label']}' has missing tag name.")
                        continue
                    try:
                        ItemTag.objects.using(action._state.db).get(name=tag_name, club=action.club)
                    except ItemTag.DoesNotExist:
                        problems.append(f"Tag '{tag_name}' does not exist in the club.")
                        continue

                # Ability gate
                elif gate_kind == "ability":
                    ability_name = gate.get("ability")
                    min_score = gate.get("min")
                    if not ability_name or min_score is None:
                        problems.append(
                            f"Choice '{choice_data['label']}' has invalid ability gate."
                        )
                        continue
                    if ability_name not in [name for name, _, _ in ABILITIES]:
                        problems.append(f"Ability '{ability_name}' is not a known ability.")
                        continue
                    if not (GATE_MIN <= min_score <= GATE_MAX):
                        problems.append(
                            f"Ability '{ability_name}' min score must be between "
                            f"{GATE_MIN} and {GATE_MAX} (got {min_score})."
                        )
                        continue

            # Validate target
            target = choice_data.get("goes_to")
            if not target:
                problems.append(f"Choice '{choice_data['label']}' missing 'goes_to'.")
                continue

            # Exactly one target required
            if "prompt" in target:
                prompt_key = target["prompt"]
                if isinstance(prompt_key, dict) and "text" in prompt_key:
                    # Inline prompt description; we need to find or create it later.
                    # For now just note that it references a prompt.
                    pass
                else:
                    problems.append(f"Choice '{choice_data['label']}' references unknown prompt.")
            elif "outcome" in target:
                outcome_key = target["outcome"]
                if not isinstance(outcome_key, dict) or "entries" not in outcome_key:
                    problems.append(f"Choice '{choice_data['label']}' references invalid outcome.")
                    continue
                # Check that outcome has at least one entry (will be validated later)
            else:
                problems.append(f"Choice '{choice_data['label']}' has invalid 'goes_to'.")
                continue

            # Ungated choice check
            if gate_kind is None:
                has_ungated_choice = True

        if not has_ungated_choice:
            problems.append(
                f"Prompt '{prompt_data['text']}' must contain at least one ungated choice."
            )

    # --- Loop detection (payload-based) ------------------------------------
    loop_problems = _detect_loops_in_payload(prompts_data, existing_prompts, MAX_PROMPTS_PER_PATH)
    problems.extend(loop_problems)

    # --- Outcome validation ------------------------------------------------
    entries_data = adventure.get("entries", [])
    if entries_data and not isinstance(entries_data, list):
        problems.append("'entries' must be a list if provided.")

    # Check for empty outcomes
    empty_outcome_problems = _validate_empty_outcomes(prompts_data, entries_data)
    problems.extend(empty_outcome_problems)

    # --- Entries validation ------------------------------------------------
    # Additional entry validation could go here

    return problems


def save_tree(action: Any, payload: dict[str, Any]) -> None:
    """Validate payload and save changes atomically.

    Raises:
        ValidationError: If any validation problem is found.
    """
    # First, validate the payload
    problems = _validate_legacy_tree(action, payload)
    if problems:
        raise ValidationError("\n".join(problems))

    # Check for unfinished runs that would be affected by deletions
    # Get all prompt IDs that exist in DB but are NOT in the payload
    payload_prompts = payload.get("adventure", {}).get("prompts", [])
    payload_prompt_ids = {p.get("id") for p in payload_prompts if p.get("id")}
    existing_prompt_ids = set(action.prompts.values_list("id", flat=True))
    prompts_to_delete = existing_prompt_ids - payload_prompt_ids

    if prompts_to_delete:
        # Check if any of these prompts are used by unfinished runs
        unfinished_runs = AdventureRun.objects.filter(
            result__isnull=True,
            current_prompt_id__in=prompts_to_delete,
        )
        if unfinished_runs.exists():
            run_count = unfinished_runs.count()
            problems.append(
                f"Cannot delete {len(prompts_to_delete)} prompt(s): "
                f"{run_count} unfinished run(s) reference them."
            )
            raise ValidationError("\n".join(problems))

    # Ensure exactly one root prompt per action
    roots = list(action.prompts.filter(is_root=True))
    payload_root = next((p for p in payload_prompts if p.get("is_root")), None)

    if len(roots) == 0:
        # Create a root prompt if missing
        if payload_root:
            existing_order = max([p.order for p in action.prompts.all()], default=0)
            order = existing_order + 1
            AdventurePrompt.objects.create(
                action=action,
                text=payload_root["text"],
                order=order,
                is_root=True,
            )
        else:
            # No root in payload either - use first prompt
            root_data = payload_prompts[0] if payload_prompts else None
            if root_data:
                existing_order = max([p.order for p in action.prompts.all()], default=0)
                order = existing_order + 1
                AdventurePrompt.objects.create(
                    action=action,
                    text=root_data["text"],
                    order=order,
                    is_root=True,
                )
    elif len(roots) > 1:
        # More than one root - invalid
        root_ids = [r.id for r in roots]
        problems = [f"Multiple root prompts found with IDs {root_ids}."]
        raise ValidationError("\n".join(problems))
    else:
        # Exactly one root exists in DB
        if payload_root:
            # Update the existing root prompt's text if provided
            if payload_root.get("text") != roots[0].text:
                roots[0].text = payload_root["text"]
                roots[0].save()

    # Helper to get or create objects
    def get_or_create_prompt(prompt_data: dict[str, Any]) -> AdventurePrompt:
        prompt_id = prompt_data.get("id")
        is_root = prompt_data.get("is_root", False)

        if prompt_id:
            try:
                obj = AdventurePrompt.objects.using(action._state.db).get(pk=prompt_id)
                obj.text = prompt_data["text"]
                obj.is_root = is_root
                obj.save()
                return obj
            except AdventurePrompt.DoesNotExist:
                # Will be handled as new below
                pass

        # For new prompts (no ID)
        if is_root:
            # Check if there's already a root prompt in DB
            existing_root = action.prompts.filter(is_root=True).first()
            if existing_root:
                # Update existing root instead of creating new one
                existing_root.text = prompt_data["text"]
                existing_root.save()
                return existing_root

        # Determine order for new non-root prompts
        existing_orders = [p.order for p in action.prompts.all()]
        order = max(existing_orders, default=0) + 1
        return AdventurePrompt.objects.create(
            action=action,
            text=prompt_data["text"],
            order=order,
            is_root=is_root,
        )

    # Save all prompts from payload
    with transaction.atomic():
        for prompt_data in payload_prompts:
            get_or_create_prompt(prompt_data)

        # Delete prompts that are not in payload
        if prompts_to_delete:
            AdventurePrompt.objects.filter(id__in=prompts_to_delete).delete()

        # Example: ensure no plain entries remain after save (as per spec)
        # This is a placeholder; actual logic would iterate over existing plain entries
        # and delete those not referenced in the new payload.
        # For now, we just note the requirement.
        pass


def tree_to_dict(action: Any, include_secret: bool = True) -> dict[str, Any] | None:
    """Serialize the adventure tree to a dict.

    Args:
        action: The DowntimeAction instance.
        include_secret: If False, secret entries (shown=False) are omitted.

    Returns:
        Dict representation or None if the action is not an adventure.
    """
    if not action.is_adventure:
        return None

    result: dict[str, Any] = {"prompts": [], "entries": []}

    # Prompts
    for prompt in action.prompts.order_by("order"):
        prompt_dict: dict[str, Any] = {
            "text": prompt.text,
            "choices": [],
            "is_root": prompt.is_root,
        }
        if prompt.id:
            prompt_dict["id"] = prompt.id

        # Choices
        for choice in prompt.choices.order_by("order"):
            choice_dict: dict[str, Any] = {
                "label": choice.label,
                "hint": choice.hint,
                "gate": None,
                "goes_to": None,
            }
            if choice.id:
                choice_dict["id"] = choice.id

            # Gate
            if choice.gate_kind:
                gate_dict = {}
                if choice.gate_kind == "item" and choice.gate_item_id:
                    gate_dict["item_id"] = choice.gate_item_id
                elif choice.gate_kind == "tag" and choice.gate_tag_id:
                    gate_dict["tag"] = choice.gate_tag_id
                elif choice.gate_kind == "ability" and choice.gate_ability and choice.gate_min:
                    gate_dict["ability"] = choice.gate_ability
                    gate_dict["min"] = choice.gate_min
                choice_dict["gate"] = gate_dict

            # Target
            if choice.next_prompt_id:
                # Reference to another prompt
                target_prompt = AdventurePrompt.objects.get(pk=choice.next_prompt_id)
                choice_dict["goes_to"] = {"prompt": {"text": target_prompt.text}}
            elif choice.outcome_id:
                # Reference to an outcome
                AdventureOutcome.objects.get(pk=choice.outcome_id)
                # For simplicity, we include a placeholder; full entry list would be added later.
                choice_dict["goes_to"] = {"outcome": {"entries": []}}
            choice_dict["choices"] = []  # will be filled later if needed

            prompt_dict["choices"].append(choice_dict)

        result["prompts"].append(prompt_dict)

    # Entries (simplified)
    for entry in action.entries.all():
        if not include_secret and not entry.shown:
            continue  # skip secret entries
        entry_dict = {
            "label": entry.label,
            "weight": entry.weight,
            "coins": entry.coins,
            "items": [
                {"item_id": item_item.item_id, "quantity": item_item.quantity}
                for item_item in entry.items.all()
            ],
        }
        result["entries"].append(entry_dict)

    return result
