"""Remove starting background entry change kind."""

from django.db import transaction

from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentTemplate,
)

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .starting_background_entry import _build_unsaved_entry, _lines_text
from .starting_common import (
    BACKGROUND_SPEC,
    active_template,
    entries_equal,
    entry_snapshot,
    format_cp,
    lookup_background,
    restore_entry,
    review_context,
    template_for_apply,
)

KIND_KEY = "starting_background_entry_remove"
LABEL = "Remove starting background entry"

# Keys the admin edit form may re-post. Posted template/background values are
# ignored; everything is derived from the entry itself.
ALLOWED_KEYS = {
    "entry_id",
    "template_id",
    "template_name",
    "active_template_id",
    "background",
}


def _load_entry(club, entry_id) -> StartingEquipmentBackgroundEntry:
    if not isinstance(entry_id, int) or isinstance(entry_id, bool):
        raise ChangeInvalid("entry_id must be an integer.")
    entry = StartingEquipmentBackgroundEntry.objects.for_club(club).filter(pk=entry_id).first()
    if entry is None:
        raise ChangeInvalid(
            f"No starting background entry with id {entry_id} in this club."
        ) from None
    return entry


def validate(club, raw: dict) -> dict:
    """Validate a remove proposal; the display keys are recomputed from the entry.

    Posted ``template_id``/``template_name``/``background`` are ignored: they
    are re-derived from the entry so an admin edit re-post always round-trips.
    A posted ``active_template_id`` is kept; otherwise the active template id
    now is used.
    """
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - ALLOWED_KEYS
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    entry_id = raw.get("entry_id")
    if entry_id is None:
        raise ChangeInvalid("entry_id is required.")
    if not isinstance(entry_id, int) or isinstance(entry_id, bool):
        raise ChangeInvalid("entry_id must be an integer.")

    entry = _load_entry(club, entry_id)

    given_active = raw.get("active_template_id")
    if given_active is not None:
        if not isinstance(given_active, int) or isinstance(given_active, bool):
            raise ChangeInvalid("active_template_id must be a whole number.")
        active_template_id = given_active
    else:
        current_active = active_template(club)
        active_template_id = current_active.pk if current_active else None

    return {
        "entry_id": entry.pk,
        "template_id": entry.template_id,
        "template_name": entry.template.name,
        "active_template_id": active_template_id,
        "background": entry.background_option.name,
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot of the entry to be removed."""
    entry = _load_entry(club, cleaned["entry_id"])
    return {**entry_snapshot(entry, BACKGROUND_SPEC), "entry_id": entry.pk}


def apply(change, actor=None):
    """Apply the removal: delete the entry (lines cascade) after the stale check."""
    payload = change.effective_payload or {}
    club = change.club
    with transaction.atomic():
        template = template_for_apply(club, payload)
        entry = (
            StartingEquipmentBackgroundEntry.objects.for_club(club)
            .filter(pk=payload["entry_id"], template=template)
            .first()
        )
        if entry is None:
            raise ChangeInvalid(
                f"No starting background entry with id {payload['entry_id']} in this club."
            ) from None

        # Stale check: compare current content with snapshot
        current_snap = entry_snapshot(entry, BACKGROUND_SPEC)
        if not entries_equal(current_snap, change.before or {}):
            raise ChangeInvalid("changed since proposed")

        template = entry.template
        background_name = entry.background_option.name
        entry_id = entry.pk

        # Delete entry (lines cascade)
        entry.delete()

        change.applied = {
            "entry_id": entry_id,
            "removed": True,
            "background": background_name,
            "template_id": template.pk,
            "template_name": template.name,
        }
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

    club = change.club
    with transaction.atomic():
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            raise ChangeNotUndoable("template no longer exists")

        # Refuse if an entry for that background now exists
        existing = StartingEquipmentBackgroundEntry.objects.filter(
            template=template, background_option__name__iexact=background_name
        ).first()
        if existing:
            raise ChangeNotUndoable("an entry for this background already exists")

        # Refuse if background is no longer active
        try:
            lookup_background(club, background_name)
        except ChangeInvalid:
            raise ChangeInvalid(
                f'There is no active background "{background_name}" in this club. '
                "Add it first on the Character options page."
            ) from None

        # Restore entry from before snapshot
        restore_entry(template, BACKGROUND_SPEC, change.before)


def diff(change) -> list[DiffRow]:
    """Return list of DiffRow for before/after."""
    before = change.before or {}
    payload = change.effective_payload or {}
    applied = change.applied or {}
    club = change.club

    # Template / background: read from payload (posted) and before/applied.
    template_name_before = before.get("template_name") or payload.get("template_name", "—")
    template_name_after = applied.get("template_name") or payload.get("template_name", "—")
    bg_before = before.get("background") or before.get("name", "—")
    bg_after = applied.get("background") or payload.get("background", "—")

    # Coins / items only exist on the before side.
    coins_before = format_cp(before["coins_cp"]) if before.get("coins_cp") is not None else "—"
    items_before = _lines_text(club, before.get("lines", [])) if before else "—"

    return [
        DiffRow("Template", template_name_before, template_name_after),
        DiffRow("Background", bg_before, bg_after),
        DiffRow("Coins", coins_before, "Removed"),
        DiffRow("Items", items_before, "Removed"),
    ]


def preview(change):
    """Before shows the entry (from the payload template + before name); after empty."""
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
        )
        if built:
            before_entries.append(built)

    # After entries empty (removed)
    after_entries = []

    ctx = review_context(change, before_entries, after_entries)
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change) -> str:
    """Human-readable summary."""
    payload = change.effective_payload or {}
    before = change.before or {}
    template_name = payload.get("template_name", "unknown template")
    background = payload.get("background") or before.get("name", "unknown background")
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
