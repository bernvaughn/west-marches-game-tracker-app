"""Starting class entry change kind (A43).

One proposal replaces the whole class entry (class, level range, base coins
and every line) for one starting equipment template. The entry is matched by
``entry_id`` or by class plus exact level range; no match means a new entry.
The old entry is snapshotted at proposal time, replaced in one transaction at
approval, and restored (or the created entry removed) by undo.
"""

from django.db import transaction

from agent_access.mcp.limits import MAX_INT
from items.models import Item
from ledger.coins import format_coins
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)

from . import register
from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotUndoable,
    DiffRow,
    fmt_value,
    is_whole,
    reject_unknown,
)
from .starting_common import (
    CLASS_SPEC,
    active_template,
    clean_gold_option,
    entries_equal,
    entry_snapshot,
    format_cp,
    gold_text,
    lookup_class,
    resolve_gold_option,
    resolve_template,
    restore_entry,
    review_context,
    template_for_apply,
    validate_lines,
)

KIND_KEY = "starting_class_entry"
LABEL = "Starting class entry"

TOOL_KEYS = {
    "class_name",
    "min_level",
    "max_level",
    "coins_cp",
    "lines",
    "template",
    "entry_id",
    "gold_option_cp",
}
STORED_KEYS = {"template_id", "template_name", "active_template_id"}
ALLOWED_KEYS = TOOL_KEYS | STORED_KEYS

MIN_LEVEL = 1
MAX_LEVEL = 20


def range_label(min_level, max_level) -> str:
    if is_whole(min_level) and is_whole(max_level):
        return f"levels {min_level}-{max_level}"
    return "levels ?-?"


def overlap_message(class_name: str, min_level, max_level, others) -> str:
    existing = ", ".join(
        f"{class_name} levels {entry.min_level}-{entry.max_level}" for entry in others
    )
    return f"{class_name} levels {min_level}-{max_level} overlaps the existing {existing}."


def find_entry(template, class_option, min_level, max_level, *, exclude_id=None):
    """Find the entry of this class at exactly this range in the template."""
    qs = StartingEquipmentClassEntry.objects.for_club(template.club).filter(
        template=template,
        class_option=class_option,
        min_level=min_level,
        max_level=max_level,
    )
    if exclude_id is not None:
        qs = qs.exclude(pk=exclude_id)
    return qs.first()


def overlapping_entries(template, class_option, min_level, max_level, *, exclude_id=None):
    """Other entries of the same class whose range intersects the proposed one."""
    qs = StartingEquipmentClassEntry.objects.for_club(template.club).filter(
        template=template,
        class_option=class_option,
        min_level__lte=max_level,
        max_level__gte=min_level,
    )
    if exclude_id is not None:
        qs = qs.exclude(pk=exclude_id)
    return list(qs)


def resolve_template_for_validate(club, raw: dict):
    """Resolve the target template from `template_id` (stored payload) or `template`.

    Returns (template, active_template_id). A stored `active_template_id` is
    kept as given so an unchanged admin edit re-validates to the same payload.
    """
    if "template_id" in raw:
        template_id = raw["template_id"]
        if not is_whole(template_id):
            raise ChangeInvalid("template_id must be a whole number.")
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            name = raw.get("template_name") or f"id={template_id}"
            raise ChangeInvalid(f'The template "{name}" no longer exists in this club.')
        given_active = raw.get("active_template_id")
        if given_active is not None and not is_whole(given_active):
            raise ChangeInvalid("active_template_id must be a whole number.")
        return template, given_active

    resolved = resolve_template(club, raw.get("template"))
    return resolved["template"], resolved["active_template_id"]


def validate(club, raw: dict) -> dict:
    """Validate a class entry proposal; returns the cleaned, stored payload."""
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    reject_unknown(raw, ALLOWED_KEYS)

    class_name = raw.get("class_name")
    if not isinstance(class_name, str) or not class_name.strip():
        raise ChangeInvalid("class_name is required.")
    class_option = lookup_class(club, class_name)

    min_level = raw.get("min_level")
    max_level = raw.get("max_level")
    if not is_whole(min_level):
        raise ChangeInvalid("min_level must be a whole number between 1 and 20.")
    if not is_whole(max_level):
        raise ChangeInvalid("max_level must be a whole number between 1 and 20.")
    if not MIN_LEVEL <= min_level <= MAX_LEVEL:
        raise ChangeInvalid("min_level must be between 1 and 20.")
    if not MIN_LEVEL <= max_level <= MAX_LEVEL:
        raise ChangeInvalid("max_level must be between 1 and 20.")
    if min_level > max_level:
        raise ChangeInvalid("min_level must be at most max_level.")

    coins_cp = raw.get("coins_cp")
    if not is_whole(coins_cp):
        raise ChangeInvalid("coins_cp must be a whole number.")
    if coins_cp < 0 or coins_cp > MAX_INT:
        raise ChangeInvalid("coins_cp must be between 0 and 2147483647.")

    lines = validate_lines(club, raw.get("lines"), allow_refs=True)

    entry_id = raw.get("entry_id")
    if entry_id is not None and not is_whole(entry_id):
        raise ChangeInvalid("entry_id must be a whole number.")

    named_template = raw.get("template")
    if named_template is not None and not isinstance(named_template, str):
        raise ChangeInvalid("template must be a template name.")
    has_named = bool(named_template and named_template.strip())

    # An entry_id with no named template targets the entry's own template.
    template = None
    active_template_id = None
    if "template_id" not in raw and entry_id is not None and not has_named:
        entry0 = StartingEquipmentClassEntry.objects.for_club(club).filter(pk=entry_id).first()
        if entry0 is not None:
            template = entry0.template
            active = active_template(club)
            active_template_id = active.pk if active else None
    if template is None:
        template, active_template_id = resolve_template_for_validate(club, raw)

    entry = None
    if entry_id is not None:
        entry = (
            StartingEquipmentClassEntry.objects.for_club(club)
            .filter(pk=entry_id, template=template)
            .first()
        )
        if entry is None:
            raise ChangeInvalid(
                f'No class entry with id {entry_id} in the template "{template.name}".'
            )
        if entry.class_option_id != class_option.pk:
            raise ChangeInvalid(
                f"Entry {entry_id} is for class {entry.class_option.name}, "
                f"not {class_option.name}. "
                "Remove the entry and add a new one to change the class."
            )
    else:
        entry = find_entry(template, class_option, min_level, max_level)
        entry_id = entry.pk if entry else None

    overlaps = overlapping_entries(
        template, class_option, min_level, max_level, exclude_id=entry_id
    )
    if overlaps:
        raise ChangeInvalid(overlap_message(class_option.name, min_level, max_level, overlaps))

    cleaned = {
        "class_name": class_option.name,
        "min_level": min_level,
        "max_level": max_level,
        "coins_cp": coins_cp,
        "lines": lines,
        "entry_id": entry_id,
        "template_id": template.pk,
        "template_name": template.name,
        "active_template_id": active_template_id,
    }
    clean_gold_option(raw, cleaned)
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot the matched entry, or {} when the proposal creates a new one."""
    template = template_for_apply(club, cleaned)
    entry = None
    if cleaned.get("entry_id") is not None:
        entry = (
            StartingEquipmentClassEntry.objects.for_club(club)
            .filter(pk=cleaned["entry_id"], template=template)
            .first()
        )
    if entry is None:
        class_option = lookup_class(club, cleaned["class_name"])
        entry = find_entry(template, class_option, cleaned["min_level"], cleaned["max_level"])
    if entry is None:
        return {}
    return {**entry_snapshot(entry, CLASS_SPEC), "entry_id": entry.pk}


def _payload_snapshot(payload: dict, current_gold: int | None = None) -> dict:
    """Build an entry-shaped snapshot from the cleaned payload (the after state).

    A payload without `gold_option_cp` keeps `current_gold`.
    """
    lines = []
    for line in payload.get("lines", []):
        cleaned_line = {"quantity": line["quantity"], "item_id": line.get("item_id")}
        cleaned_line["choice_group"] = line.get("choice_group", "")
        cleaned_line["choice_option"] = line.get("choice_option", "")
        cleaned_line["coins_cp"] = line.get("coins_cp", 0)
        lines.append(cleaned_line)
    return {
        "name": payload["class_name"],
        "min_level": payload["min_level"],
        "max_level": payload["max_level"],
        "coins_cp": payload["coins_cp"],
        "gold_option_cp": resolve_gold_option(payload, current_gold),
        "lines": lines,
    }


def _check_appliable_lines(club, lines) -> None:
    """Refuse unresolved bundle refs and items retired since validation."""
    for idx, line in enumerate(lines):
        if "item_ref" in line and line.get("item_ref") is not None:
            raise ChangeInvalid(f"Line {idx}: item_ref {line['item_ref']} is still unresolved.")
        item = Item.objects.for_club(club).filter(pk=line.get("item_id")).first()
        if item is None:
            raise ChangeInvalid(f"Line {idx}: item {line.get('item_id')} no longer exists.")
        if item.retired:
            raise ChangeInvalid(f"Line {idx}: item {item.name} is retired.")


def apply(change, actor):
    """Replace the whole entry and its lines in one transaction."""
    payload = change.effective_payload or {}
    club = change.club
    with transaction.atomic():
        template = template_for_apply(club, payload)
        class_option = lookup_class(club, payload["class_name"])
        entry_id = payload.get("entry_id")

        entry = None
        if entry_id is not None:
            entry = (
                StartingEquipmentClassEntry.objects.for_club(club)
                .filter(pk=entry_id, template=template)
                .first()
            )
            if entry is None:
                raise ChangeInvalid(
                    "The class entry was removed since it was proposed. "
                    "Open it again and re-propose."
                )
            current = entry_snapshot(entry, CLASS_SPEC)
            if not entries_equal(current, change.before or {}):
                raise ChangeInvalid(
                    "This class entry changed since it was proposed. Open it again and re-propose."
                )
        else:
            existing = find_entry(
                template, class_option, payload["min_level"], payload["max_level"]
            )
            if existing is not None:
                raise ChangeInvalid(
                    f"An entry for {class_option.name} levels "
                    f"{payload['min_level']}-{payload['max_level']} already exists."
                )

        overlaps = overlapping_entries(
            template,
            class_option,
            payload["min_level"],
            payload["max_level"],
            exclude_id=entry_id,
        )
        if overlaps:
            raise ChangeInvalid(
                overlap_message(
                    class_option.name, payload["min_level"], payload["max_level"], overlaps
                )
            )

        _check_appliable_lines(club, payload.get("lines", []))

        after = _payload_snapshot(payload, entry.gold_option_cp if entry else None)
        entry = restore_entry(template, CLASS_SPEC, after, entry)
        change.applied = {
            **entry_snapshot(entry, CLASS_SPEC),
            "entry_id": entry.pk,
            "created": entry_id is None,
        }
    return entry


def undo(change, actor) -> None:
    """Restore the snapshot entry, or remove the created one."""
    if change.status != "approved":
        raise ChangeNotUndoable("Only approved changes can be undone")

    payload = change.effective_payload or {}
    club = change.club
    with transaction.atomic():
        template = template_for_apply(club, payload)
        applied = change.applied or {}
        applied_id = applied.get("entry_id")
        entry = (
            StartingEquipmentClassEntry.objects.for_club(club)
            .filter(pk=applied_id, template=template)
            .first()
            if applied_id is not None
            else None
        )
        if entry is None:
            raise ChangeNotUndoable("The class entry no longer exists.")
        if not entries_equal(entry_snapshot(entry, CLASS_SPEC), applied):
            raise ChangeNotUndoable("The class entry changed since approval.")

        before = change.before or {}
        if not before.get("name"):
            # The proposal created the entry: undo removes it.
            entry.lines.all().delete()
            entry.delete()
            return

        class_option = lookup_class(club, before["name"])
        overlaps = overlapping_entries(
            template,
            class_option,
            before["min_level"],
            before["max_level"],
            exclude_id=entry.pk,
        )
        if overlaps:
            raise ChangeNotUndoable(
                overlap_message(
                    class_option.name, before["min_level"], before["max_level"], overlaps
                )
            )
        restore_entry(template, CLASS_SPEC, before, entry)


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


def diff(change) -> list[DiffRow]:
    """Before/after rows for the review page."""
    club = change.club
    payload = change.effective_payload or {}
    before = change.before or {}
    before_lines = before.get("lines", [])
    after_lines = payload.get("lines", [])
    return [
        DiffRow(
            label="Class",
            before=fmt_value(before.get("name")),
            after=fmt_value(payload.get("class_name")),
        ),
        DiffRow(
            label="Levels",
            before=(
                fmt_value(
                    f"{before['min_level']}-{before['max_level']}"
                    if "min_level" in before
                    else None
                )
            ),
            after=(
                fmt_value(f"{payload['min_level']}-{payload['max_level']}")
                if "min_level" in payload
                else "—"
            ),
        ),
        DiffRow(
            label="Base coins",
            before=fmt_value(format_cp(before["coins_cp"]) if "coins_cp" in before else None),
            after=(fmt_value(format_cp(payload["coins_cp"])) if "coins_cp" in payload else "—"),
        ),
        DiffRow(
            label="Gold instead of the kit",
            before=gold_text(before.get("gold_option_cp")),
            after=gold_text(resolve_gold_option(payload, before.get("gold_option_cp"))),
        ),
        DiffRow(
            label="Lines",
            before=fmt_value(_lines_text(club, before_lines)),
            after=fmt_value(_lines_text(club, after_lines)),
        ),
    ]


def _unsaved_line(club, line: dict):
    item_id = line.get("item_id")
    item = None
    if item_id is not None:
        item = Item.objects.for_club(club).filter(pk=item_id).first()
    if item is None:
        item = Item(name=str(line.get("item_ref") or f"item {item_id}"))
    group = line.get("choice_group", "")
    return StartingEquipmentClassLine(
        item=item,
        quantity=line.get("quantity", 1),
        is_choice=bool(group),
        choice_group=group,
        choice_option=line.get("choice_option", ""),
        coins_cp=line.get("coins_cp", 0),
    )


def _unsaved_entry(
    club, name: str, coins_cp, min_level, max_level, gold_option_cp=None
) -> StartingEquipmentClassEntry:
    from character_options.models import CharacterClass

    class_option = CharacterClass.objects.for_club(club).filter(
        name__iexact=name
    ).first() or CharacterClass(name=name, club=club)
    return StartingEquipmentClassEntry(
        class_option=class_option,
        coins_cp=coins_cp or 0,
        gold_option_cp=gold_option_cp,
        min_level=min_level if is_whole(min_level) else 1,
        max_level=max_level if is_whole(max_level) else 20,
    )


def preview(change):
    """Before/after blocks through the shared starting equipment template."""
    club = change.club
    payload = change.effective_payload or {}
    before = change.before or {}

    before_entries = []
    if before.get("name"):
        entry = _unsaved_entry(
            club,
            before["name"],
            before.get("coins_cp", 0),
            before.get("min_level"),
            before.get("max_level"),
            before.get("gold_option_cp"),
        )
        before_entries.append(
            (entry, [_unsaved_line(club, line) for line in before.get("lines", [])])
        )

    after_entries = []
    if payload.get("class_name"):
        entry = _unsaved_entry(
            club,
            payload["class_name"],
            payload.get("coins_cp", 0),
            payload.get("min_level"),
            payload.get("max_level"),
            resolve_gold_option(payload, before.get("gold_option_cp")),
        )
        after_entries.append(
            (entry, [_unsaved_line(club, line) for line in payload.get("lines", [])])
        )

    ctx = review_context(change, before_entries, after_entries)
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change) -> str:
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "unknown template")
    class_name = payload.get("class_name") or (change.before or {}).get("name")
    if not class_name:
        return f"{LABEL}: {template_name}"
    min_level = payload.get("min_level", "?")
    max_level = payload.get("max_level", "?")
    before = change.before or {}
    if before.get("name"):
        before_count = len(before.get("lines") or [])
        after_count = len(payload.get("lines") or [])
        action = f"replaces {before_count} lines with {after_count}"
    else:
        action = "new"
    return (
        f"Starting class entry: {class_name} levels {min_level}-{max_level} "
        f'in "{template_name}" ({action})'
    )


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
