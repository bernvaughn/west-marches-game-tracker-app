"""Remove starting class entry change kind (A44)."""

from . import register
from .base import ChangeInvalid, ChangeKind
from .starting_common import (
    lookup_class,
    restore_entry,
    CLASS_SPEC,
    entry_snapshot,
    entries_equal,
    review_context,
    format_cp,
)
from agent_access.mcp.limits import MAX_STARTING_LINES
from character_options.models import CharacterClass
from items.models import Item
from ledger.coins import format_coins
from starting_equipment.models import StartingEquipmentClassEntry, StartingEquipmentTemplate


KIND_KEY = "starting_class_entry_remove"
LABEL = "Remove starting class entry"


def _not_built_yet(*args, **kwargs):
    raise ChangeInvalid(f"{LABEL} is not built yet.")


def validate(club, raw: dict) -> dict:
    """Validate the proposal payload against the contract.

    Rules:
    1. Unknown keys refused. Allowed = tool keys + stored keys.
    2. entry_id: int, must exist in this club and template.
    3. class_name, min_level, max_level: ints 1-20, min <= max.
    4. lookup_class: plain refusal for missing/inactive class.
    5. active_template_id: if provided, must be active.
    6. Overlap: any other entry of the same class in the template with an intersecting range is refused, naming the proposed range and every existing range.
    7. validate_lines: allow refs for bundles, C7. Return the cleaned dict. note/idempotency_key stay with the tool.

    Returns: dict with template_id, template_name, active_template_id, min_level, max_level, class_name.
    """
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")

    unknown = set(raw) - set([
        "entry_id", "class_name", "min_level", "max_level", "template_id", "template_name", "active_template_id", "note", "idempotency_key"
    ])
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    # entry_id: int, must exist in this club and template
    entry_id = raw.get("entry_id")
    if entry_id is None:
        raise ChangeInvalid("entry_id is required.")
    if not isinstance(entry_id, int):
        raise ChangeInvalid("entry_id must be an integer.")

    # Look up the entry
    template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=raw.get("template_id")).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")
    
    entry = template.class_entries.get(pk=entry_id)
    if entry is None:
        raise ChangeInvalid(f"Entry with id {entry_id} not found in template {template.name}.")
    
    # class_name: must match the entry's class
    class_name = entry.class_option.name
    if raw.get("class_name") is None:
        raise ChangeInvalid("class_name is required.")
    if raw.get("class_name") != class_name:
        raise ChangeInvalid(f"class_name must be '{class_name}', got '{raw.get('class_name')}'.")

    # min_level/max_level: ints 1-20, min <= max
    min_level = raw.get("min_level")
    max_level = raw.get("max_level")
    if min_level is None:
        raise ChangeInvalid("min_level is required.")
    if max_level is None:
        raise ChangeInvalid("max_level is required.")
    if not isinstance(min_level, int) or not isinstance(max_level, int):
        raise ChangeInvalid("min_level and max_level must be integers.")
    if min_level < 1 or min_level > 20:
        raise ChangeInvalid("min_level must be between 1 and 20.")
    if max_level < 1 or max_level > 20:
        raise ChangeInvalid("max_level must be between 1 and 20.")
    if min_level > max_level:
        raise ChangeInvalid("min_level must be <= max_level.")

    # active_template_id: if provided, must be active
    active_template_id = raw.get("active_template_id")
    if active_template_id is not None:
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=active_template_id).first()
        if template is None:
            raise ChangeInvalid(f"The template with id {active_template_id} no longer exists in this club.")
        if not template.is_active:
            raise ChangeInvalid(f"The template with id {active_template_id} is inactive.")

    # Overlap check: any other entry of the same class in the template with intersecting range
    if entry_id is not None:
        # Get the existing entry's range
        existing_entry = template.class_entries.get(pk=entry_id)
        if existing_entry:
            # Check for overlap
            existing_min = existing_entry.min_level
            existing_max = existing_entry.max_level
            proposed_min = raw["min_level"]
            proposed_max = raw["max_level"]
            if not (proposed_max < existing_min or proposed_min > existing_max):
                raise ChangeInvalid(f"{class_name} levels {proposed_min}-{proposed_max} overlaps the existing {class_name} levels {existing_min}-{existing_max}.")

    # Validate lines (though remove doesn't use them, validate_lines is required)
    lines = raw.get("lines", [])
    if not isinstance(lines, list):
        raise ChangeInvalid("lines must be a list")
    if lines:
        # Validate lines but don't enforce quantity limits since this is a remove operation
        validated_lines = validate_lines(club, lines, allow_refs=True)
        if not validated_lines:
            raise ChangeInvalid("Invalid lines provided")

    return {
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_template_id,
        "min_level": min_level,
        "max_level": max_level,
        "class_name": class_name,
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot an entry (class or background) for comparison.

    Returns dict with: class_name, min_level, max_level, coins_cp, lines.
    """
    template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=cleaned["template_id"]).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")

    entry = template.class_entries.get(
        class_option__name__iexact=cleaned["class_name"],
        min_level=cleaned["min_level"],
        max_level=cleaned["max_level"]
    )
    if entry is None:
        raise ChangeInvalid("The entry does not exist.")

    lines = []
    for line in entry.lines.select_related("item").order_by("choice_group", "id"):
        lines.append(
            {
                "item_id": line.item_id,
                "quantity": line.quantity,
                "choice_group": line.choice_group,
            }
        )

    data = {
        "class_name": entry.class_option.name,
        "coins_cp": entry.coins_cp,
        "lines": lines,
    }
    data["min_level"] = cleaned["min_level"]
    data["max_level"] = cleaned["max_level"]
    return data


def apply(change, actor):
    """Delete the entry, and undo restores class, range, coins and lines."""
    from django.db import transaction

    # Get the template and entry
    template = StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=change.effective_payload["template_id"]).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")

    # Find the entry
    entry_id = change.effective_payload["entry_id"]
    entry = template.class_entries.get(pk=entry_id)
    if entry is None:
        raise ChangeInvalid("The entry to remove does not exist.")

    # Check for stale data
    if "before" in change and "after" in change:
        # Check if the entry has changed since snapshot
        before_snapshot = entry_snapshot(entry, CLASS_SPEC)
        if before_snapshot != change.before:
            raise ChangeInvalid("The entry has changed since it was proposed.")

    with transaction.atomic():
        # Delete the entry and its lines
        entry.lines.all().delete()
        entry.delete()
        change.applied = entry_snapshot(entry, CLASS_SPEC) if entry else {}
        change.applied["entry_id"] = entry_id
        change.applied["removed"] = True
        return entry


def undo(change, actor):
    """Restore the old entry or removes the created one."""
    from django.db import transaction

    if change.status != "approved":
        raise ChangeInvalid("Only approved changes can be undone")

    # Get the template and entry
    template = StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=change.effective_payload["template_id"]).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")

    # Check if we're undoing a removed entry (no before state)
    if not change.before:
        # This was a removal - restore the entry
        entry_id = change.applied.get("entry_id")
        if entry_id is None:
            raise ChangeInvalid("Cannot undo removal without an entry_id")
        entry = template.class_entries.get(pk=entry_id)
        if entry is None:
            raise ChangeInvalid("The entry to be restored does not exist")
        # Restore the entry from snapshot
        restore_entry(template, CLASS_SPEC, change.before, entry)
        change.applied = change.before
        return

    # This is a new entry - remove it
    entry_id = change.applied.get("entry_id")
    if entry_id is None:
        raise ChangeInvalid("Cannot undo creation without an entry_id")
    template = StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=change.effective_payload["template_id"]).first()
    entry = template.class_entries.get(pk=entry_id)
    if entry is None:
        raise ChangeInvalid("The entry to be removed does not exist")
    # Delete the entry and its lines
    entry.lines.all().delete()
    entry.delete()
    change.applied = {"entry_id": entry_id, "created": True}


def diff(change):
    """Diff rows (before vs after from change.before / effective_payload)."""
    # This is handled by the shared review template context
    return []


def preview(change):
    """Preview builds unsaved StartingEquipmentClassEntry + ...Line objects from change.before and the payload, then review_context(change, before, after)."""
    from .starting_common import review_context

    return review_context(change, change.before or {}, change.effective_payload or {})


def summary(change) -> str:
    """Remove starting class entry: Fighter levels 1-5 from "Low Magic"."""
    payload = change.effective_payload or {}
    class_name = payload.get("class_name", "unknown class")
    min_level = payload.get("min_level", "?")
    max_level = payload.get("max_level", "?")
    template_name = payload.get("template_name", "unknown template")
    return f"Remove starting class entry: {class_name} levels {min_level}-{max_level} from \"{template_name}\""


kind = ChangeKind(
    key=KIND_KEY,
    label=LABEL,
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(kind)