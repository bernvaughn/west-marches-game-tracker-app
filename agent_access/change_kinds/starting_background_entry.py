"""Starting background entry change kind."""

from django.db import transaction

from agent_access.mcp.limits import MAX_INT
from character_options.models import Background
from items.models import Item
from ledger.coins import format_coins
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentTemplate,
)

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable
from .starting_common import (
    BACKGROUND_SPEC,
    MAX_STARTING_LINES,
    clean_gold_option,
    entries_equal,
    entry_snapshot,
    format_cp,
    gold_text,
    lookup_background,
    resolve_gold_option,
    resolve_template,
    restore_entry,
    review_context,
    template_for_apply,
    validate_lines,
)

KIND_KEY = "starting_background_entry"
LABEL = "Starting background entry"


def _validate_payload(club, payload):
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
        "gold_option_cp",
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

    # Background lookup (canonical name)
    background_name = payload.get("background")
    if not isinstance(background_name, str) or not background_name.strip():
        errors["background"] = "background is required"
    else:
        try:
            bg = lookup_background(club, background_name)
            background_name = bg.name  # store canonical name
        except ChangeInvalid as e:
            errors["background"] = str(e)

    # Coins
    coins_cp = payload.get("coins_cp")
    if (
        not isinstance(coins_cp, int)
        or isinstance(coins_cp, bool)
        or coins_cp < 0
        or coins_cp > MAX_INT
    ):
        errors["coins_cp"] = f"coins_cp must be an integer between 0 and {MAX_INT}"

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
    try:
        clean_gold_option(payload, cleaned)
    except ChangeInvalid as e:
        raise ChangeInvalid(str(e), errors={"gold_option_cp": str(e)}) from None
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


def _line_text(club, line: dict) -> str:
    item_id = line.get("item_id")
    item_ref = line.get("item_ref")
    if item_id is not None:
        item = Item.objects.for_club(club).filter(pk=item_id).first()
        name = item.name if item else f"item {item_id}"
    else:
        name = str(item_ref)
    text = f"{line.get('quantity', 1)}× {name}"
    if line.get("coins_cp"):
        text = f"{text} (+{format_coins(line['coins_cp'])})"
    group = line.get("choice_group")
    if group:
        option = line.get("choice_option")
        label = f'choice "{group}" option "{option}"' if option else f'choice "{group}"'
        text = f"{label}: {text}"
    return text


def _lines_text(club, lines) -> str:
    return "; ".join(_line_text(club, line) for line in lines or [])


def _build_unsaved_entry(club, template_id, bg_name, coins_cp, lines_data, gold_option_cp=None):
    """Build unsaved entry and lines for preview."""
    template = StartingEquipmentTemplate.objects.filter(pk=template_id).first()
    if not template:
        return None
    bg = Background.objects.filter(club=club, name__iexact=bg_name, is_active=True).first()
    if not bg:
        # A background the same bundle adds does not exist yet: preview an unsaved one.
        bg = Background(name=bg_name, club=club)
    entry = StartingEquipmentBackgroundEntry(
        template=template,
        background_option=bg,
        coins_cp=coins_cp,
        gold_option_cp=gold_option_cp,
    )
    lines = []
    for line_data in lines_data or []:
        item_id = line_data.get("item_id")
        item = Item.objects.for_club(club).filter(pk=item_id).first() if item_id else None
        if item is None:
            item = Item(name=line_data.get("item_ref") or f"item {item_id}")
        line = StartingEquipmentBackgroundLine(
            background_entry=entry,
            item=item,
            quantity=line_data["quantity"],
            is_choice=bool(line_data.get("choice_group")),
            choice_group=line_data.get("choice_group", ""),
            choice_option=line_data.get("choice_option", ""),
            coins_cp=line_data.get("coins_cp", 0),
        )
        lines.append(line)
    return (entry, lines)


def apply(change, actor=None):
    """Apply the proposal: create or replace entry."""
    payload = change.effective_payload or {}
    club = change.club
    with transaction.atomic():
        cleaned = _validate_payload(club, payload)

        template = template_for_apply(club, cleaned)
        background_name = cleaned["background"]

        # Load current entry if any
        current_entry = None
        try:
            current_entry = StartingEquipmentBackgroundEntry.objects.get(
                template=template, background_option__name__iexact=background_name
            )
        except StartingEquipmentBackgroundEntry.DoesNotExist:
            pass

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
            "gold_option_cp": resolve_gold_option(
                cleaned, current_entry.gold_option_cp if current_entry else None
            ),
            "lines": cleaned["lines"],
        }

        # Restore or create entry in one transaction
        entry = restore_entry(template, BACKGROUND_SPEC, new_snap, entry=current_entry)

        change.applied = {
            **entry_snapshot(entry, BACKGROUND_SPEC),
            "entry_id": entry.pk,
            "created": current_entry is None,
        }
    return entry


def undo(change, actor=None):
    """Undo the proposal: restore old entry or delete created one."""
    if change.status != "approved":
        raise ChangeNotUndoable("Only approved changes can be undone")

    payload = change.effective_payload or {}
    template_id = payload.get("template_id")
    background_name = payload.get("background")
    if not template_id or not background_name:
        raise ChangeInvalid("template_id and background required for undo")

    club = change.club
    with transaction.atomic():
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            raise ChangeNotUndoable("template no longer exists")

        entry = None
        try:
            entry = StartingEquipmentBackgroundEntry.objects.get(
                template=template, background_option__name__iexact=background_name
            )
        except StartingEquipmentBackgroundEntry.DoesNotExist:
            raise ChangeNotUndoable("entry not found for undo") from None

        # Check if entry changed after approval
        current_snap = entry_snapshot(entry, BACKGROUND_SPEC)
        if not entries_equal(current_snap, change.applied):
            raise ChangeNotUndoable("edited after")

        if change.before == {}:
            # The proposal created the entry: undo removes it.
            entry.lines.all().delete()
            entry.delete()
        else:
            # Updated entry: restore to before state
            restore_entry(template, BACKGROUND_SPEC, change.before, entry=entry)


def diff(change) -> list:
    """Return list of DiffRow for before/after.

    ``change.before`` is an entry snapshot with keys ``name``, ``coins_cp``,
    ``lines`` (no template keys). The template comes from the payload (the same
    template on both sides of a replace; a create has no before). The background
    name comes from ``before["name"]``.
    """
    from .base import DiffRow

    payload = change.effective_payload or {}
    before = change.before or {}
    club = change.club

    # Template: same template on both sides of a replace; a create has no before.
    template_name_before = payload.get("template_name", "—") if before else "—"
    template_name_after = payload.get("template_name", "—")

    # Background: the snapshot carries the background name under "name".
    bg_before = before.get("name", "—")
    bg_after = payload.get("background", "—")

    # Coins
    coins_before = format_cp(before["coins_cp"]) if before.get("coins_cp") is not None else "—"
    coins_after = format_cp(payload.get("coins_cp", 0)) if payload else "—"

    gold_before = gold_text(before.get("gold_option_cp"))
    gold_after = gold_text(resolve_gold_option(payload, before.get("gold_option_cp")))

    # Items
    items_before = _lines_text(club, before.get("lines", [])) if before else "—"
    items_after = _lines_text(club, payload.get("lines", [])) if payload else "—"

    return [
        DiffRow("Template", template_name_before, template_name_after),
        DiffRow("Background", bg_before, bg_after),
        DiffRow("Coins", coins_before, coins_after),
        DiffRow("Gold instead of the kit", gold_before, gold_after),
        DiffRow("Items", items_before, items_after),
    ]


def preview(change):
    """Build unsaved entry objects and render review template.

    The same `_build_unsaved_entry` helper builds both sides. The template is
    taken from the payload (same template for before and after); the before
    background name comes from ``before["name"]``.
    """
    club = change.club
    payload = change.effective_payload or {}
    before = change.before or {}

    before_entries = []
    if before.get("name"):
        built = _build_unsaved_entry(
            club,
            payload.get("template_id"),
            before.get("name"),
            before.get("coins_cp", 0),
            before.get("lines", []),
            before.get("gold_option_cp"),
        )
        if built:
            before_entries.append(built)

    after_entries = []
    if payload.get("background"):
        built = _build_unsaved_entry(
            club,
            payload.get("template_id"),
            payload.get("background"),
            payload.get("coins_cp", 0),
            payload.get("lines", []),
            resolve_gold_option(payload, before.get("gold_option_cp")),
        )
        if built:
            after_entries.append(built)

    ctx = review_context(change, before_entries, after_entries)
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change):
    """Human-readable summary."""
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "unknown template")
    background = payload.get("background") or (change.before or {}).get("name")
    if not background:
        return f"{LABEL}: {template_name}"
    before = change.before or {}
    if before.get("name"):
        before_count = len(before.get("lines") or [])
        after_count = len(payload.get("lines") or [])
        before_word = "line" if before_count == 1 else "lines"
        after_word = "line" if after_count == 1 else "lines"
        action = f"replaces {before_count} {before_word} with {after_count} {after_word}"
    else:
        action = "new"
    return f'Starting background entry: {background} in "{template_name}" ({action})'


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
