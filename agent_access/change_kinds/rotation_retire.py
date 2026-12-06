"""The rotation_retire change kind."""

from django.utils import timezone

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import _date_iso, _parse_date
from .rotation import find_rotation, rotation_fields, validate_rotation_id

FIELD_LABELS = {
    "end_date": "End date",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: rotation_id plus end_date.

    - Rejects unknown keys
    - rotation_id required (a whole number) and identifies the rotation
    - end_date optional; defaults to today when omitted
    - End not before the rotation's start date

    Collects all errors and raises once with an errors dict.
    """
    errors = {}

    unknown = set(raw.keys()) - {"rotation_id", "end_date"}
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"

    try:
        rotation_id = validate_rotation_id(raw.get("rotation_id"))
    except ChangeInvalid as exc:
        errors["rotation_id"] = str(exc)
        rotation_id = None

    rotation = None
    if rotation_id:
        rotation = find_rotation(club, rotation_id)
        if rotation is None:
            errors["rotation_id"] = f"No rotation with id {rotation_id} in this club."

    end_date = None
    if "end_date" in raw:
        try:
            end_date = _parse_date(raw.get("end_date"))
        except ChangeInvalid as exc:
            errors["end_date"] = str(exc)
    if end_date is None:
        end_date = timezone.localdate()

    if rotation and rotation.open_date and end_date < rotation.open_date:
        errors["end_date"] = "The end date must not be before the start date."

    if errors:
        first_error = next(iter(errors.values()))
        raise ChangeInvalid(first_error, errors=errors)

    return {"rotation_id": rotation_id, "end_date": _date_iso(end_date)}


def snapshot(club, cleaned: dict) -> dict:
    """Full snapshot of the rotation's current state for stale checking."""
    rotation_id = cleaned.get("rotation_id")
    rotation = find_rotation(club, rotation_id) if rotation_id else None
    return rotation_fields(rotation) if rotation else {}


def apply(change, actor):
    """Set the rotation's end_date (never deletes it), store `applied`, return it.

    Refuses (ChangeInvalid) if the rotation's state no longer matches the
    snapshot taken at proposal time ("changed since proposal").
    Re-checks end-not-before-start at apply time.
    """
    from shops.models import Rotation

    rotation_id = change.effective_payload["rotation_id"]
    rotation = Rotation.objects.for_club(change.club).filter(pk=rotation_id).first()
    if rotation is None:
        raise ChangeInvalid(f"No rotation with id {rotation_id} in this club.")

    # Stale check: full rotation state must match the snapshot taken at proposal.
    current = rotation_fields(rotation)
    if current != change.before:
        raise ChangeInvalid(
            "This rotation changed since it was proposed. Open it again and re-propose.",
        )

    # Re-check end-not-before-start at apply time (start_date could have changed).
    new_end_date = _parse_date(change.effective_payload["end_date"])
    if rotation.open_date and new_end_date and new_end_date < rotation.open_date:
        raise ChangeInvalid(
            "The end date must not be before the start date.",
            errors={"end_date": "The end date must not be before the start date."},
        )

    rotation.close_date = new_end_date
    rotation.save()

    change.applied = rotation_fields(rotation)
    change.target = rotation
    return rotation


def undo(change, actor) -> None:
    """Restore the prior end_date if the rotation exists and is untouched."""
    from shops.models import Rotation

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    rotation_id = change.effective_payload["rotation_id"]
    rotation = Rotation.objects.for_club(change.club).filter(pk=rotation_id).first()
    if rotation is None:
        raise ChangeNotUndoable("The rotation no longer exists")

    # Check if the rotation was edited after it was retired (compare full state).
    if rotation_fields(rotation) != change.applied:
        raise ChangeNotUndoable("The rotation was edited after it was retired")

    # Restore only the end_date from the snapshot.
    before = change.before or {}
    if "end_date" in before:
        rotation.close_date = _parse_date(before["end_date"])
        rotation.save()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow for the end_date: before = snapshot, after = payload."""
    rows = []
    before = change.before or {}
    payload = change.effective_payload or {}
    rows.append(
        DiffRow(
            label=FIELD_LABELS["end_date"],
            before=_fmt(before.get("end_date")),
            after=_fmt(payload.get("end_date", before.get("end_date"))),
        )
    )
    return rows


def _fmt(value):
    if value is None or value == "":
        return "—"
    return str(value)


rotation_retire = ChangeKind(
    key="rotation_retire",
    label="Retire rotation",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(rotation_retire)
