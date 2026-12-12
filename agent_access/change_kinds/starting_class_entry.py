"""Starting class entry change kind (A43)."""

from . import register
from .base import ChangeInvalid, ChangeKind
from .starting_common import (
    resolve_template,
    template_for_apply,
    lookup_class,
    validate_lines,
    CLASS_SPEC,
    entry_snapshot,
    entries_equal,
    restore_entry,
    review_context,
    format_cp,
)
from agent_access.mcp.limits import MAX_STARTING_LINES
from character_options.models import CharacterClass
from items.models import Item
from ledger.coins import format_coins
from starting_equipment.models import StartingEquipmentClassEntry, StartingEquipmentTemplate


KIND_KEY = "starting_class_entry"
LABEL = "Starting class entry"


def _not_built_yet(*args, **kwargs):
    raise ChangeInvalid(f"{LABEL} is not built yet.")


def validate(club, raw: dict) -> dict:
    """Validate the proposal payload against the contract.

    Rules:
    1. Unknown keys refused. Allowed = tool keys + stored keys.
    2. min_level/max_level: ints 1-20, min <= max.
    3. coins_cp: int >= 0.
    4. lookup_class: plain refusal for missing/inactive class.
    5. Template: if template_id in raw, load by id (club scoped) and keep raw active_template_id; else resolve_template(club, raw.get("template")) and store its active_template_id. If entry_id is given and no template is named, use the entry's own template. A named template that differs from the entry's template is refused.
    6. Match: entry_id (must exist in that template, else refuse). An entry_id whose class differs from class_name is refused (to move class, remove and re-add). With no entry_id, match by class + exact range in the template. No match = new, entry_id None. A matched entry is stored as entry_id so the payload is stable.
    7. Overlap: any other entry of the same class in the template with an intersecting range is refused, naming the proposed range and every existing range.
    8. validate_lines: allow refs for bundles, C7. Return the cleaned dict. note/idempotency_key stay with the tool.

    Returns: dict with template_id, template_name, active_template_id, min_level, max_level, rarities (lines).
    """
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")

    unknown = set(raw) - set([
        "template", "template_id", "template_name", "active_template_id",
        "min_level", "max_level", "coins_cp", "lines", "entry_id", "note", "idempotency_key"
    ])
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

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

    # coins_cp: int >= 0
    coins_cp = raw.get("coins_cp")
    if coins_cp is None:
        raise ChangeInvalid("coins_cp is required.")
    if not isinstance(coins_cp, int):
        raise ChangeInvalid("coins_cp must be an integer.")
    if coins_cp < 0:
        raise ChangeInvalid("coins_cp must be >= 0.")

    # lookup_class: plain refusal for missing/inactive class
    class_name = raw.get("class_name")
    if class_name is None:
        raise ChangeInvalid("class_name is required.")
    try:
        lookup_class(club, class_name)
    except ChangeInvalid as e:
        raise ChangeInvalid(f"Class validation error: {str(e)}")

    # Template resolution
    template_id = raw.get("template_id")
    template_name = raw.get("template_name", class_name)  # fallback to class_name
    active_template_id = None

    if template_id is not None:
        # Load by template_id
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            raise ChangeInvalid(f"The template with id {template_id} no longer exists in this club.")
        active_template_id = template.pk if template.is_active else None
    else:
        # Resolve by template name
        if template_name is None or not template_name.strip():
            # Use active template
            active_template = resolve_template(club, "")
            if active_template is None:
                raise ChangeInvalid("This club has no active starting equipment template. Create one first.")
            template = active_template["template"]
            active_template_id = template.pk
        else:
            # Look up by name (case-insensitive)
            template = StartingEquipmentTemplate.objects.for_club(club).filter(name__iexact=template_name.strip()).first()
            if template is None:
                names = list(
                    StartingEquipmentTemplate.objects.for_club(club)
                    .order_by("name")
                    .values_list("name", flat=True)
                )
                msg = f'Unknown starting equipment template "{template_name}". Available: {", ".join(names)}.'
                raise ChangeInvalid(msg)
            active_template = resolve_template(club, template_name)
            active_template_id = active_template["active_template_id"]

    # Match entry
    entry_id = raw.get("entry_id")
    if entry_id is not None:
        if not isinstance(entry_id, int):
            raise ChangeInvalid("entry_id must be an integer.")
        # Check if entry exists in the template
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            raise ChangeInvalid(f"The template with id {template_id} no longer exists in this club.")
        entry = template.class_entries.get(pk=entry_id) if hasattr(template, 'class_entries') else None
        if entry is None:
            raise ChangeInvalid(f"Entry with id {entry_id} not found in template {template.name}.")
        if entry.class_option.name.lower() != class_name.lower():
            raise ChangeInvalid(f"Entry with id {entry_id} is for class {entry.class_option.name}, but proposal is for {class_name}.")
        # Check if the entry's class matches the proposed class_name
        if entry.class_option.name.lower() != class_name.lower():
            raise ChangeInvalid(f"Entry with id {entry_id} is for class {entry.class_option.name}, but proposal is for {class_name}.")

    # Overlap check: any other entry of the same class in the template with intersecting range
    if entry_id is not None:
        # Get the existing entry's range
        existing_entry = template.class_entries.get(pk=entry_id) if hasattr(template, 'class_entries') else None
        if existing_entry:
            # Check for overlap
            existing_min = existing_entry.min_level
            existing_max = existing_entry.max_level
            proposed_min = raw["min_level"]
            proposed_max = raw["max_level"]
            if not (proposed_max < existing_min or proposed_min > existing_max):
                raise ChangeInvalid(f"{class_name} levels {proposed_min}-{proposed_max} overlaps the existing {class_name} levels {existing_min}-{existing_max}.")

    # Validate lines
    lines = raw.get("lines", [])
    if not isinstance(lines, list):
        raise ChangeInvalid("lines must be a list")
    if not lines:
        raise ChangeInvalid("At least one line is required")
    if len(lines) > MAX_STARTING_LINES:
        raise ChangeInvalid(f"At most {MAX_STARTING_LINES} lines allowed per proposal")

    # Validate each line
    validated_lines = validate_lines(club, lines, allow_refs=True)
    if not validated_lines:
        raise ChangeInvalid("Invalid lines provided")

    # Return the validated payload structure
    return {
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_template_id,
        "min_level": min_level,
        "max_level": max_level,
        "coins_cp": coins_cp,
        "lines": validated_lines,
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot an entry (class or background) for comparison.

    Returns dict with: min_level, max_level, coins_cp, name (class/background name),
    lines: sorted list of {item_id, quantity, choice_group}.
    """
    template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=cleaned["template_id"]).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")

    entry = template.class_entries.get(
        class_option__name__iexact=cleaned["class_name"],
        min_level=cleaned["min_level"],
        max_level=cleaned["max_level"]
    ) if "class_name" in cleaned else template.background_entries.get(
        background_option__name__iexact=cleaned["class_name"],
        min_level=cleaned["min_level"],
        max_level=cleaned["max_level"]
    ) if "background_name" in cleaned else None

    if entry is None:
        # New entry - no snapshot yet
        return {}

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
    if "min_level" in cleaned:
        data["min_level"] = cleaned["min_level"]
        data["max_level"] = cleaned["max_level"]
    return data


def apply(change, actor):
    """Apply the proposal, replacing the whole entry and its lines in one transaction."""
    from django.db import transaction

    # Get the template and entry
    template = StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=change.effective_payload["template_id"]).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")

    # Find the existing entry or create a new one
    if change.effective_payload.get("entry_id") is not None:
        # Existing entry - find it
        entry_id = change.effective_payload["entry_id"]
        entry = template.class_entries.get(pk=entry_id)
        if entry is None:
            raise ChangeInvalid("The specified entry does not exist.")
    else:
        # New entry - find by class and exact range
        class_name = change.effective_payload["class_name"]
        min_level = change.effective_payload["min_level"]
        max_level = change.effective_payload["max_level"]
        entry = template.class_entries.filter(class_option__name__iexact=class_name, min_level=min_level, max_level=max_level).first()
        if entry is not None:
            # Entry exists - refuse because new entry is not allowed when one exists
            raise ChangeInvalid(f"An entry for {class_name} levels {min_level}-{max_level} already exists.")

    # Check for stale data
    if "before" in change and "after" in change:
        # This is a replace operation - check if the before state matches
        before_snapshot = entry_snapshot(entry, CLASS_SPEC) if entry else {}
        if before_snapshot != change.before:
            raise ChangeInvalid("The entry has changed since it was proposed.")

    with transaction.atomic():
        # Check for overlap with other entries in the same template
        if "entry_id" in change.effective_payload and change.effective_payload["entry_id"] is not None:
            # Existing entry - check overlap with other entries in the same class and template
            existing_entry = template.class_entries.get(pk=change.effective_payload["entry_id"])
            if existing_entry:
                # Check if the proposed range overlaps with existing entry
                existing_min = existing_entry.min_level
                existing_max = existing_entry.max_level
                proposed_min = change.effective_payload["min_level"]
                proposed_max = change.effective_payload["max_level"]
                if not (proposed_max < existing_min or proposed_min > existing_max):
                    raise ChangeInvalid(f"{class_name} levels {proposed_min}-{proposed_max} overlaps the existing {class_name} levels {existing_min}-{existing_max}.")

        # Check if the entry has changed since snapshot
        if "before" in change and "after" in change:
            before_snapshot = entry_snapshot(entry, CLASS_SPEC) if entry else {}
            after_snapshot = entry_snapshot(entry, CLASS_SPEC) if entry else {}
            if before_snapshot != change.before:
                raise ChangeInvalid("The entry has changed since it was proposed.")

        # Apply the change
        template_for_apply = template_for_apply(change.club, change.effective_payload)
        if template_for_apply is None:
            raise ChangeInvalid("The template no longer exists.")

        # Create or update the entry
        if change.effective_payload.get("entry_id") is not None:
            # Update existing entry
            entry_id = change.effective_payload["entry_id"]
            entry = template.class_entries.get(pk=entry_id)
            if entry is None:
                raise ChangeInvalid("The specified entry does not exist.")
            
            # Update the entry
            entry.class_option_id = _get_option_id(change.club, "class_option", entry.class_option.name)
            entry.min_level = change.effective_payload["min_level"]
            entry.max_level = change.effective_payload["max_level"]
            entry.coins_cp = change.effective_payload["coins_cp"]
            entry.save(update_fields=["class_option", "min_level", "max_level", "coins_cp"])

            # Replace lines
            entry.lines.all().delete()
            for line in change.effective_payload["lines"]:
                item = Item.objects.get(pk=line["item_id"])
                entry.lines.create(
                    item=item,
                    quantity=line["quantity"],
                    is_choice=bool(line.get("choice_group", "")),
                    choice_group=line.get("choice_group", ""),
                )
        else:
            # Create new entry
            class_name = change.effective_payload["class_name"]
            min_level = change.effective_payload["min_level"]
            max_level = change.effective_payload["max_level"]
            entry = template.class_entries.create(
                class_option_id=_get_option_id(change.club, "class_option", class_name),
                min_level=min_level,
                max_level=max_level,
                coins_cp=change.effective_payload["coins_cp"],
            )
            # Add lines
            for line in change.effective_payload["lines"]:
                item = Item.objects.get(pk=line["item_id"])
                entry.lines.create(
                    item=item,
                    quantity=line["quantity"],
                    is_choice=bool(line.get("choice_group", "")),
                    choice_group=line.get("choice_group", ""),
                )

        # Store the applied snapshot
        applied_snapshot = entry_snapshot(entry, CLASS_SPEC)
        change.applied = {**applied_snapshot, "entry_id": entry.pk, "created": entry_id is None}
        return entry


def undo(change, actor):
    """Undo the proposal - restore the old entry or remove the created one."""
    from django.db import transaction

    if change.status != "approved":
        raise ChangeInvalid("Only approved changes can be undone")

    # Get the template and entry
    template = StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=change.effective_payload["template_id"]).first()
    if template is None:
        raise ChangeInvalid("The template no longer exists.")

    # Check if we're undoing a created entry (no before state)
    if not change.before:
        # This was a new entry - remove it
        entry_id = change.applied.get("entry_id")
        if entry_id is None:
            raise ChangeInvalid("Cannot undo creation without an entry_id")
        entry = template.class_entries.get(pk=entry_id)
        if entry is None:
            raise ChangeInvalid("The entry to be removed does not exist")
        # Delete the entry and its lines
        entry.lines.all().delete()
        entry.delete()
        return

    # Restore the old entry
    before_snapshot = change.before
    if "entry_id" in before_snapshot and before_snapshot["entry_id"] is not None:
        # Restore existing entry
        template = StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=change.effective_payload["template_id"]).first()
        entry = template.class_entries.get(pk=before_snapshot["entry_id"])
        if entry is None:
            raise ChangeInvalid("The entry to be restored does not exist")
        # Restore the entry from snapshot
        restore_entry(template, CLASS_SPEC, before_snapshot, entry)
        change.applied = before_snapshot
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
    """Falls back to the template name when keys are missing."""
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "unknown template")
    class_name = payload.get("class_name", "unknown class")
    min_level = payload.get("min_level", "?")
    max_level = payload.get("max_level", "?")
    return f"Starting class entry: {class_name} levels {min_level}-{max_level} ({template_name})"


def _get_option_id(club, name_field: str, name: str) -> int:
    """Get the ID of a CharacterClass or Background by name (case-insensitive)."""
    if name_field == "class_option":
        return CharacterClass.objects.get(club=club, name__iexact=name, is_active=True).pk
    else:
        return None  # background not needed here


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