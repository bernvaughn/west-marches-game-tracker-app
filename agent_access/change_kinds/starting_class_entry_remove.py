"""Remove starting class entry change kind (A44).

A remove proposal deletes exactly one class entry (identified by ``entry_id``)
and its lines. The entry carries its template, so the tool takes no template
argument. Undo recreates the entry with its class, range, coins and lines.
"""

from django.db import transaction

from starting_equipment.models import StartingEquipmentClassEntry

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .starting_class_entry import (
    _is_int,
    _lines_text,
    _unsaved_entry,
    _unsaved_line,
    overlap_message,
    overlapping_entries,
)
from .starting_common import (
    CLASS_SPEC,
    entries_equal,
    entry_snapshot,
    format_cp,
    lookup_class,
    restore_entry,
    review_context,
    template_for_apply,
)

KIND_KEY = "starting_class_entry_remove"
LABEL = "Remove starting class entry"

ALLOWED_KEYS = {
    "entry_id",
    "class_name",
    "min_level",
    "max_level",
    "template_id",
    "template_name",
    "active_template_id",
}


def _load_entry(club, entry_id) -> StartingEquipmentClassEntry:
    if not _is_int(entry_id):
        raise ChangeInvalid("entry_id must be a whole number.")
    entry = StartingEquipmentClassEntry.objects.for_club(club).filter(pk=entry_id).first()
    if entry is None:
        raise ChangeInvalid(f"No class entry with id {entry_id} in this club.")
    return entry


def validate(club, raw: dict) -> dict:
    """Validate a remove proposal; the display keys are recomputed from the entry."""
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - ALLOWED_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    entry_id = raw.get("entry_id")
    if entry_id is None:
        raise ChangeInvalid("entry_id is required.")
    entry = _load_entry(club, entry_id)

    given_active = raw.get("active_template_id")
    if given_active is not None and not _is_int(given_active):
        raise ChangeInvalid("active_template_id must be a whole number.")

    return {
        "entry_id": entry.pk,
        "class_name": entry.class_option.name,
        "min_level": entry.min_level,
        "max_level": entry.max_level,
        "template_id": entry.template_id,
        "template_name": entry.template.name,
        "active_template_id": given_active,
    }


def snapshot(club, cleaned: dict) -> dict:
    entry = _load_entry(club, cleaned["entry_id"])
    return {**entry_snapshot(entry, CLASS_SPEC), "entry_id": entry.pk}


def apply(change, actor):
    """Delete the entry (lines cascade) after the stale check."""
    payload = change.effective_payload or {}
    club = change.club
    with transaction.atomic():
        template = template_for_apply(club, payload)
        entry = (
            StartingEquipmentClassEntry.objects.for_club(club)
            .filter(pk=payload["entry_id"], template=template)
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
                "This class entry changed since it was proposed. "
                "Open it again and re-propose."
            )
        change.applied = {
            **current,
            "entry_id": entry.pk,
            "removed": True,
        }
        entry.lines.all().delete()
        entry.delete()
    return template


def undo(change, actor) -> None:
    """Recreate the removed entry with its class, range, coins and lines."""
    if change.status != "approved":
        raise ChangeNotUndoable("Only approved changes can be undone")

    payload = change.effective_payload or {}
    club = change.club
    before = change.before or {}
    with transaction.atomic():
        template = template_for_apply(club, payload)
        class_option = lookup_class(club, before["name"])
        overlaps = overlapping_entries(
            template,
            class_option,
            before["min_level"],
            before["max_level"],
        )
        if overlaps:
            raise ChangeNotUndoable(
                overlap_message(
                    class_option.name, before["min_level"], before["max_level"], overlaps
                )
            )
        restore_entry(template, CLASS_SPEC, before, None)


def diff(change) -> list[DiffRow]:
    club = change.club
    before = change.before or {}
    return [
        DiffRow(label="Class", before=fmt_value(before.get("name")), after="Removed"),
        DiffRow(
            label="Levels",
            before=(
                fmt_value(f"{before['min_level']}-{before['max_level']}")
                if "min_level" in before
                else "—"
            ),
            after="Removed",
        ),
        DiffRow(
            label="Base coins",
            before=fmt_value(format_cp(before["coins_cp"]) if "coins_cp" in before else None),
            after="Removed",
        ),
        DiffRow(
            label="Lines",
            before=fmt_value(_lines_text(club, before.get("lines", []))),
            after="Removed",
        ),
    ]


def preview(change):
    """Before shows the entry; after is empty (removed)."""
    club = change.club
    before = change.before or {}
    before_entries = []
    if before.get("name"):
        entry = _unsaved_entry(
            club,
            before["name"],
            before.get("coins_cp", 0),
            before.get("min_level"),
            before.get("max_level"),
        )
        before_entries.append(
            (entry, [_unsaved_line(club, line) for line in before.get("lines", [])])
        )
    ctx = review_context(change, before_entries, [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change) -> str:
    payload = change.effective_payload or {}
    template_name = payload.get("template_name", "unknown template")
    class_name = payload.get("class_name") or (change.before or {}).get("name")
    if not class_name:
        return f"{LABEL}: {template_name}"
    min_level = payload.get("min_level", "?")
    max_level = payload.get("max_level", "?")
    return (
        f'Remove starting class entry: {class_name} levels {min_level}-{max_level} '
        f'from "{template_name}"'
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
