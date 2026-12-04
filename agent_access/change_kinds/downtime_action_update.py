"""The downtime_action_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import (
    FIELDS,
    _date_iso,
    _parse_date,
    action_fields,
    find_action,
    validate_cost,
    validate_dates,
    validate_description,
    validate_name,
)

EDITABLE = ["description", "cost", "start_date", "end_date"]

FIELD_LABELS = {
    "name": "Name",
    "description": "Description",
    "cost": "Cost (points)",
    "start_date": "Start date",
    "end_date": "End date",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus the fields to change.

    - Rejects unknown keys
    - Name required (200 max) and identifies the action (case-insensitive)
    - Accepts named fields to change: description, cost, start_date, end_date
    - Validates each field; end not before start (merged with existing values)
    - At least one field must be provided
    """
    unknown = set(raw.keys()) - set(FIELDS)
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))

    action = find_action(club, name)
    if action is None:
        raise ChangeInvalid(
            f"No downtime action with name {name!r} in this club.",
            errors={"name": f"No downtime action with name {name!r} in this club."},
        )

    provided = [field for field in EDITABLE if field in raw]
    if not provided:
        message = "At least one of description, cost, start_date or end_date must be provided."
        raise ChangeInvalid(message, errors={"__all__": message})

    cleaned = {"name": name}

    if "description" in raw:
        cleaned["description"] = validate_description(raw["description"])

    if "cost" in raw:
        cleaned["cost"] = validate_cost(raw["cost"])

    start_date = action.start_date
    if "start_date" in raw:
        start_date = _parse_date(raw["start_date"])
    end_date = action.end_date
    if "end_date" in raw:
        end_date = _parse_date(raw["end_date"])
    validate_dates(start_date, end_date)
    if "start_date" in raw:
        cleaned["start_date"] = _date_iso(start_date)
    if "end_date" in raw:
        cleaned["end_date"] = _date_iso(end_date)

    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Current field values of the action."""
    action = find_action(club, cleaned["name"])
    return action_fields(action) if action else {}


def apply(change, actor):
    """Update the named fields of the action, store `applied`, return it.

    Refuses (ChangeInvalid) if the action's current fields no longer match the
    snapshot taken at proposal time ("changed since proposal").
    """
    from downtime.models import DowntimeAction

    name = change.effective_payload["name"]
    action = DowntimeAction.objects.for_club(change.club).filter(name__iexact=name).first()
    if action is None:
        raise ChangeInvalid(f"No downtime action with name {name!r} in this club.")

    # Stale check: current fields must match the snapshot taken at proposal.
    if action_fields(action) != change.before:
        raise ChangeInvalid(
            "This action changed since it was proposed. Open it again and re-propose.",
        )

    for field, value in change.effective_payload.items():
        if field == "name":
            continue
        if field == "description":
            action.description = value
        elif field == "cost":
            action.cost = value
        elif field == "start_date":
            action.start_date = _parse_date(value)
        elif field == "end_date":
            action.end_date = _parse_date(value)
    action.save()

    change.applied = action_fields(action)
    change.target = action
    return action


def undo(change, actor) -> None:
    """Restore the snapshot if the action exists, is untouched, and has no entries."""
    from downtime.models import DowntimeAction

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    name = change.effective_payload["name"]
    action = DowntimeAction.objects.for_club(change.club).filter(name__iexact=name).first()
    if action is None:
        raise ChangeNotUndoable("The action no longer exists")

    if action_fields(action) != change.applied:
        raise ChangeNotUndoable("The action was edited after it was updated")

    if action.entries.exists():
        raise ChangeNotUndoable("The action has entries")

    for field, value in change.before.items():
        if field == "name":
            continue
        if field == "description":
            action.description = value
        elif field == "cost":
            action.cost = value
        elif field == "start_date":
            action.start_date = _parse_date(value)
        elif field == "end_date":
            action.end_date = _parse_date(value)
    action.save()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field: before = snapshot, after = payload."""
    rows = []
    before = change.before or {}
    payload = change.effective_payload or {}
    for field in FIELDS:
        rows.append(
            DiffRow(
                label=FIELD_LABELS[field],
                before=_fmt(before.get(field)),
                after=_fmt(payload.get(field, before.get(field))),
            )
        )
    return rows


def _fmt(value):
    if value is None or value == "":
        return "—"
    return str(value)


downtime_action_update = ChangeKind(
    key="downtime_action_update",
    label="Update downtime action",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(downtime_action_update)
