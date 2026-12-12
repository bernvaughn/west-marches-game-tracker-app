"""Remove starting background entry change kind."""

from character_options.models import Background
from items.models import Item
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentTemplate,
)

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable
from .starting_common import (
    BACKGROUND_SPEC,
    entries_equal,
    entry_snapshot,
    format_cp,
    restore_entry,
    review_context,
)

KIND_KEY = "starting_background_entry_remove"
LABEL = "Remove starting background entry"


def validate(club, payload):
    """Validate payload for removal proposal."""
    errors = {}
    entry_id = payload.get("entry_id")
    if entry_id is None:
        errors["entry_id"] = "entry_id is required"
    else:
        try:
            entry_id = int(entry_id)
        except (TypeError, ValueError):
            errors["entry_id"] = "entry_id must be an integer"
    if errors:
        raise ChangeInvalid("Validation failed", errors=errors)
    # Check existence and club scoping
    try:
        StartingEquipmentBackgroundEntry.objects.for_club(club).get(pk=entry_id)
    except StartingEquipmentBackgroundEntry.DoesNotExist:
        raise ChangeInvalid(
            f"No starting background entry with id {entry_id} in this club."
        ) from None
    return {"entry_id": entry_id}


def snapshot(club, cleaned):
    """Snapshot of the entry to be removed."""
    entry_id = cleaned["entry_id"]
    try:
        entry = StartingEquipmentBackgroundEntry.objects.for_club(club).get(pk=entry_id)
    except StartingEquipmentBackgroundEntry.DoesNotExist:
        raise ChangeInvalid(
            f"No starting background entry with id {entry_id} in this club."
        ) from None
    return entry_snapshot(entry, BACKGROUND_SPEC)


def apply(change, actor=None):
    """Apply the removal: delete the entry."""
    payload = change.effective_payload or {}
    entry_id = payload.get("entry_id")
    if entry_id is None:
        raise ChangeInvalid("entry_id required for apply")

    # Find entry by id (club-scoped)
    try:
        entry = StartingEquipmentBackgroundEntry.objects.for_club(change.club).get(pk=entry_id)
    except StartingEquipmentBackgroundEntry.DoesNotExist:
        raise ChangeInvalid(
            f"No starting background entry with id {entry_id} in this club."
        ) from None

    # Stale check: compare current content with snapshot
    current_snap = entry_snapshot(entry, BACKGROUND_SPEC)
    if not entries_equal(current_snap, change.before):
        raise ChangeInvalid("changed since proposed")

    template = entry.template
    background_name = entry.background_option.name

    # Delete entry (lines cascade)
    entry.delete()

    change.applied = {
        "entry_id": entry_id,
        "removed": True,
        "background": background_name,
        "template_id": template.pk,
        "template_name": template.name,
    }
    change.status = "approved"
    return template


def undo(change, actor=None):
    """Undo the removal: recreate the entry."""
    if change.status != "approved":
        raise ChangeNotUndoable("undo requires approved status")

    applied = change.applied
    entry_id = applied.get("entry_id")
    background_name = applied.get("background")
    template_id = applied.get("template_id")
    if not entry_id or not background_name or not template_id:
        raise ChangeInvalid("Insufficient data for undo")

    # Refuse if an entry for that background now exists
    template = (
        StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=template_id).first()
    )
    if template is None:
        raise ChangeNotUndoable("template no longer exists")

    existing = StartingEquipmentBackgroundEntry.objects.filter(
        template=template, background_option__name__iexact=background_name
    ).first()
    if existing:
        raise ChangeNotUndoable("an entry for this background already exists")

    # Refuse if background is no longer active
    bg = Background.objects.filter(
        club=change.club, name__iexact=background_name, is_active=True
    ).first()
    if bg is None:
        raise ChangeInvalid(
            f'There is no active background "{background_name}" in this club. '
            "Add it first on the Character options page."
        )

    # Restore entry from before snapshot
    restore_entry(template, BACKGROUND_SPEC, change.before)

    change.status = "reversed"
    change.applied = {}


def diff(change):
    """Return list of DiffRow for before/after."""
    from .base import DiffRow

    before = change.before
    applied = change.applied or {}

    rows = []

    # Template
    template_name_before = before.get("template_name", "—")
    template_name_after = applied.get("template_name", "—")
    rows.append(DiffRow("Template", template_name_before, template_name_after))

    # Background
    bg_before = before.get("background", "—")
    bg_after = applied.get("background", "—")
    rows.append(DiffRow("Background", bg_before, bg_after))

    # Coins
    coins_before = format_cp(before.get("coins_cp", 0)) if before else "—"
    rows.append(DiffRow("Coins", coins_before, "Removed"))

    # Items
    def items_text(lines):
        if not lines:
            return "—"
        groups = {}
        for line in lines:
            cg = line.get("choice_group", "")
            groups.setdefault(cg, []).append(line)
        parts = []
        for cg, group_lines in groups.items():
            if cg:
                item_names = []
                for line in group_lines:
                    item_names.append(f"{line['quantity']}× item#{line['item_id']}")
                parts.append(f"Pick one ({cg}): {' or '.join(item_names)}")
            else:
                for line in group_lines:
                    parts.append(f"{line['quantity']}× item#{line['item_id']}")
        return "; ".join(parts) if parts else "—"

    items_before = items_text(before.get("lines", [])) if before else "—"
    rows.append(DiffRow("Items", items_before, "Removed"))

    return rows


def preview(change):
    """Build before entry (from entry) and after empty."""
    before_entries = []
    if change.before:
        template_id = change.before.get("template_id")
        bg_name = change.before.get("background")
        if template_id and bg_name:
            template = StartingEquipmentTemplate.objects.filter(pk=template_id).first()
            if template:
                bg = Background.objects.filter(
                    club=change.club, name__iexact=bg_name, is_active=True
                ).first()
                if bg:
                    entry = StartingEquipmentBackgroundEntry(
                        template=template,
                        background_option=bg,
                        coins_cp=change.before.get("coins_cp", 0),
                    )
                    lines = []
                    for line_data in change.before.get("lines", []):
                        item = None
                        try:
                            item = Item.objects.get(pk=line_data["item_id"])
                        except Item.DoesNotExist:
                            continue
                        line = StartingEquipmentBackgroundLine(
                            background_entry=entry,
                            item=item,
                            quantity=line_data["quantity"],
                            is_choice=bool(line_data.get("choice_group")),
                            choice_group=line_data.get("choice_group", ""),
                        )
                        lines.append(line)
                    before_entries.append((entry, lines))

    # After entries empty (removed)
    after_entries = []

    ctx = review_context(change, before_entries, after_entries)
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change):
    """Human-readable summary."""
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "unknown template")
    background = payload.get("background", "unknown background")
    return f"Remove background entry: {background} from {template_name}"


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
