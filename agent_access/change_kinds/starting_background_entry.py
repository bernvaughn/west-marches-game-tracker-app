"""Starting background entry change kind."""

from character_options.models import Background
from items.models import Item
from starting_equipment.models import StartingEquipmentBackgroundEntry, StartingEquipmentTemplate

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable
from .starting_common import (
    BACKGROUND_SPEC,
    MAX_STARTING_LINES,
    entries_equal,
    entry_snapshot,
    format_cp,
    resolve_template,
    restore_entry,
    review_context,
    template_for_apply,
    validate_lines,
)

KIND_KEY = "starting_background_entry"
LABEL = "Starting background entry"


def _validate_payload(club, payload, *, for_apply=False):
    """Validate and clean payload. Returns cleaned dict."""
    errors = {}

    # Check for unknown keys
    allowed_keys = {
        "template",
        "template_id",
        "template_name",
        "active_template_id",
        "background",
        "coins_cp",
        "lines",
    }
    for key in payload:
        if key not in allowed_keys:
            errors[key] = f"Unknown key: {key}"

    # Template resolution
    template_name = payload.get("template")
    template_id = payload.get("template_id")
    template_name_repost = payload.get("template_name")
    active_template_id = payload.get("active_template_id")

    if template_name is not None:
        # Agent provided template name
        template_info = resolve_template(club, template_name)
    elif template_id is not None:
        # Re-post from admin edit: load by id
        template = template_for_apply(club, payload)
        # If template_name was edited to a different name, retarget by name
        if template_name_repost and template_name_repost != template.name:
            template_info = resolve_template(club, template_name_repost)
        else:
            template_info = {
                "template": template,
                "template_id": template.pk,
                "template_name": template.name,
                "active_template_id": active_template_id if active_template_id else template.pk,
            }
    else:
        # Use active template
        template_info = resolve_template(club, None)

    # Background lookup
    background_name = payload.get("background")
    if not background_name:
        errors["background"] = "background is required"
    else:
        bg = Background.objects.filter(
            club=club, name__iexact=background_name, is_active=True
        ).first()
        if bg is None:
            errors["background"] = (
                f'There is no active background "{background_name}" in this club. Add it first on the Character options page.'
            )

    # Coins
    coins_cp = payload.get("coins_cp")
    if not isinstance(coins_cp, int) or isinstance(coins_cp, bool) or coins_cp < 0:
        errors["coins_cp"] = "coins_cp must be a non-negative integer"

    # Lines
    lines = payload.get("lines")
    if not isinstance(lines, list) or len(lines) == 0:
        errors["lines"] = "At least one line is required"
    elif len(lines) > MAX_STARTING_LINES:
        errors["lines"] = f"At most {MAX_STARTING_LINES} lines allowed, got {len(lines)}"
    else:
        try:
            cleaned_lines = validate_lines(club, lines, allow_refs=False)
        except ChangeInvalid as e:
            errors["lines"] = str(e)

    if errors:
        # Use first error as main message
        first_msg = next(iter(errors.values()))
        raise ChangeInvalid(first_msg, errors=errors)

    cleaned = {
        "template_id": template_info["template_id"],
        "template_name": template_info["template_name"],
        "active_template_id": template_info["active_template_id"],
        "background": background_name,
        "coins_cp": coins_cp,
        "lines": cleaned_lines,
    }
    return cleaned


def validate(club, payload):
    """Validate payload for proposal creation."""
    return _validate_payload(club, payload)


def snapshot(club, cleaned):
    """Snapshot of existing entry (or empty)."""
    template = StartingEquipmentTemplate.objects.for_club(club).get(pk=cleaned["template_id"])
    background_name = cleaned["background"]
    entry = None
    try:
        entry = StartingEquipmentBackgroundEntry.objects.get(
            template=template, background_option__name__iexact=background_name
        )
    except StartingEquipmentBackgroundEntry.DoesNotExist:
        pass
    if entry is None:
        return {}
    return entry_snapshot(entry, BACKGROUND_SPEC)


def apply(change, actor=None):
    """Apply the proposal: create or replace entry."""
    # Re-validate with fresh data (retired items since proposal are refused)
    cleaned = _validate_payload(change.club, change.effective_payload, for_apply=True)

    template = template_for_apply(change.club, cleaned)
    background_name = cleaned["background"]

    # Load current entry if any
    current_entry = None
    try:
        current_entry = StartingEquipmentBackgroundEntry.objects.get(
            template=template, background_option__name__iexact=background_name
        )
    except StartingEquipmentBackgroundEntry.DoesNotExist:
        pass

    before_snapshot = entry_snapshot(current_entry, BACKGROUND_SPEC) if current_entry else {}

    # Stale checks
    if change.before == {}:
        # Create proposal: refuse if entry now exists
        if current_entry is not None:
            raise ChangeInvalid("now has an entry; re-propose")
    else:
        # Update proposal: refuse if no entry or content changed
        if current_entry is None:
            raise ChangeInvalid("changed since proposed")
        if not entries_equal(entry_snapshot(current_entry, BACKGROUND_SPEC), change.before):
            raise ChangeInvalid("changed since proposed")

    # Build new snapshot from cleaned payload
    new_snap = {
        "name": background_name,
        "coins_cp": cleaned["coins_cp"],
        "lines": cleaned["lines"],
    }

    # Ensure background is still active (validate already did, but double-check)
    bg = Background.objects.get(club=change.club, name__iexact=background_name, is_active=True)

    # Restore or create entry in one transaction
    entry = restore_entry(template, BACKGROUND_SPEC, new_snap, entry=current_entry)

    change.applied = entry_snapshot(entry, BACKGROUND_SPEC) | {"entry_id": entry.pk}
    change.status = "approved"
    return entry


def undo(change, actor=None):
    """Undo the proposal: restore old entry or delete created one."""
    if change.status != "approved":
        raise ChangeNotUndoable("undo requires approved status")

    payload = change.effective_payload
    template_id = payload.get("template_id")
    background_name = payload.get("background")
    if not template_id or not background_name:
        raise ChangeInvalid("template_id and background required for undo")

    # Find entry by template + background name (not by id)
    template = (
        StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=template_id).first()
    )
    if template is None:
        raise ChangeNotUndoable("template no longer exists")

    entry = None
    try:
        entry = StartingEquipmentBackgroundEntry.objects.get(
            template=template, background_option__name__iexact=background_name
        )
    except StartingEquipmentBackgroundEntry.DoesNotExist:
        raise ChangeNotUndoable("entry not found for undo")

    # Check if entry changed after approval
    current_snap = entry_snapshot(entry, BACKGROUND_SPEC)
    if not entries_equal(current_snap, change.applied):
        raise ChangeNotUndoable("edited after")

    if change.before == {}:
        # Created entry: delete it
        entry.delete()
    else:
        # Updated entry: restore to before state
        restore_entry(template, BACKGROUND_SPEC, change.before, entry=entry)

    change.status = "reversed"
    change.applied = {}


def diff(change):
    """Return list of DiffRow for before/after."""
    from .base import DiffRow

    payload = change.effective_payload or {}
    before = change.before
    after = payload

    rows = []

    # Template
    template_name_before = before.get("template_name", "—")
    template_name_after = after.get("template_name", "—")
    rows.append(DiffRow("Template", template_name_before, template_name_after))

    # Background
    bg_before = before.get("background", "—")
    bg_after = after.get("background", "—")
    rows.append(DiffRow("Background", bg_before, bg_after))

    # Coins
    coins_before = format_cp(before.get("coins_cp", 0)) if before else "—"
    coins_after = format_cp(after.get("coins_cp", 0)) if after else "—"
    rows.append(DiffRow("Coins", coins_before, coins_after))

    # Items
    def items_text(lines):
        if not lines:
            return "—"
        # Group by choice_group
        groups = {}
        for line in lines:
            cg = line.get("choice_group", "")
            groups.setdefault(cg, []).append(line)
        parts = []
        for cg, group_lines in groups.items():
            if cg:
                # Choice group
                item_names = []
                for l in group_lines:
                    # Need item name; we only have item_id in snapshot
                    # For diff we can't fetch item names without DB; we'll use item_id placeholder
                    # In real preview we have full objects; here we'll just show item_id
                    item_names.append(f"{l['quantity']}× item#{l['item_id']}")
                parts.append(f"Pick one ({cg}): {' or '.join(item_names)}")
            else:
                for l in group_lines:
                    parts.append(f"{l['quantity']}× item#{l['item_id']}")
        return "; ".join(parts) if parts else "—"

    items_before = items_text(before.get("lines", [])) if before else "—"
    items_after = items_text(after.get("lines", [])) if after else "—"
    rows.append(DiffRow("Items", items_before, items_after))

    return rows


def preview(change):
    """Build unsaved entry objects and render review template."""
    # Build before entries
    before_entries = []
    if change.before:
        # Load template and background to create unsaved entry with lines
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
                    # Create unsaved lines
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

    # Build after entries
    after_entries = []
    payload = change.effective_payload or {}
    if payload:
        template_id = payload.get("template_id")
        bg_name = payload.get("background")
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
                        coins_cp=payload.get("coins_cp", 0),
                    )
                    lines = []
                    for line_data in payload.get("lines", []):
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
                    after_entries.append((entry, lines))

    ctx = review_context(change, before_entries, after_entries)
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change):
    """Human-readable summary."""
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "unknown template")
    background = payload.get("background", "unknown background")
    coins_cp = payload.get("coins_cp", 0)
    lines_count = len(payload.get("lines", []))
    return f"Background entry: {background} in {template_name}, {format_cp(coins_cp)}, {lines_count} lines"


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
