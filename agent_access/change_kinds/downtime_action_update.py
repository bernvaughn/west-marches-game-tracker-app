"""The downtime_action_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .downtime_action import (
    BUILDING_LABELS,
    CREATE_FIELDS,
    _date_iso,
    _parse_date,
    action_fields,
    entries_snapshot,
    entry_diff_rows,
    fields_match,
    find_action,
    replace_entries,
    validate_building,
    validate_cost,
    validate_dates,
    validate_description,
    validate_entries,
    validate_name,
)

EDITABLE = ["building", "description", "cost", "start_date", "end_date", "entries"]

FIELD_LABELS = {
    "name": "Name",
    "building": "Building",
    "description": "Description",
    "cost": "Cost (points)",
    "start_date": "Start date",
    "end_date": "End date",
    "entries": "Rewards",
}

# Lowercase labels for the Summary column of the Proposed changes list.
SUMMARY_LABELS = {key: value.lower() for key, value in FIELD_LABELS.items()}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus the fields to change.

    - Rejects unknown keys
    - Name required (200 max) and identifies the action (case-insensitive)
    - Accepts named fields to change: building, description, cost, start_date, end_date, entries
    - Validates each field; end not before start (merged with existing values)
    - `entries` replaces the whole table when present
    - At least one field must be provided
    """
    unknown = set(raw.keys()) - set(CREATE_FIELDS) - {"name", "entries"}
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
        message = (
            "At least one of building, description, cost, start_date, end_date or entries "
            "must be provided."
        )
        raise ChangeInvalid(message, errors={"__all__": message})

    cleaned = {"name": name}

    if "building" in raw:
        cleaned["building"] = validate_building(raw["building"])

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

    if "entries" in raw:
        cleaned["entries"] = validate_entries(club, raw["entries"])

    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Current field values of the action, including its reward table."""
    action = find_action(club, cleaned["name"])
    if action is None:
        return {}
    return action_fields(action) | {"entries": entries_snapshot(action)}


def apply(change, actor):
    """Update the named fields of the action, store `applied`, return it.

    Refuses (ChangeInvalid) if the action's current fields or reward table no
    longer match the snapshot taken at proposal time ("changed since proposal").
    Entries are replaced when present in the payload.
    """
    from downtime.models import DowntimeAction

    name = change.effective_payload["name"]
    action = DowntimeAction.objects.for_club(change.club).filter(name__iexact=name).first()
    if action is None:
        raise ChangeInvalid(f"No downtime action with name {name!r} in this club.")

    # Stale check: current fields and reward table must match the snapshot.
    current = action_fields(action) | {"entries": entries_snapshot(action)}
    if not fields_match(current, change.before):
        raise ChangeInvalid(
            "This action changed since it was proposed. Open it again and re-propose.",
        )

    for field, value in change.effective_payload.items():
        if field == "name":
            continue
        if field == "description":
            action.description = value
        elif field == "building":
            action.building = value
        elif field == "cost":
            action.cost = value
        elif field == "start_date":
            action.start_date = _parse_date(value)
        elif field == "end_date":
            action.end_date = _parse_date(value)
        elif field == "entries":
            replace_entries(action, value)
    action.save()

    change.applied = action_fields(action) | {"entries": entries_snapshot(action)}
    change.target = action
    return action


def undo(change, actor) -> None:
    """Restore the snapshot if the action exists and is untouched.

    Refuses if the scalar fields or the entries differ from `applied`, or if
    any result points at a current entry ("used since"). Restores the scalar
    fields and recreates the reward table from `before["entries"]`.
    """
    from downtime.models import DowntimeAction, DowntimeResult

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    name = change.effective_payload["name"]
    action = DowntimeAction.objects.for_club(change.club).filter(name__iexact=name).first()
    if action is None:
        raise ChangeNotUndoable("The action no longer exists")

    if not fields_match(action_fields(action), change.applied, details=("entries",)):
        raise ChangeNotUndoable("The action was edited after it was updated")

    if entries_snapshot(action) != change.applied.get("entries", []):
        raise ChangeNotUndoable("The entries were changed after it was updated")

    entry_ids = list(action.plain_entries().values_list("id", flat=True))
    if DowntimeResult.objects.filter(entry_id__in=entry_ids).exists():
        raise ChangeNotUndoable("The action was used since it was updated")

    for field, value in change.before.items():
        if field == "name":
            continue
        if field == "description":
            action.description = value
        elif field == "building":
            action.building = value
        elif field == "cost":
            action.cost = value
        elif field == "start_date":
            action.start_date = _parse_date(value)
        elif field == "end_date":
            action.end_date = _parse_date(value)
    action.save()

    replace_entries(action, change.before.get("entries", []))


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field plus the reward table: before = snapshot, after = payload."""
    rows = []
    before = change.before or {}
    payload = change.effective_payload or {}
    for field in CREATE_FIELDS:
        previous = before.get(field)
        proposed = payload.get(field, previous)
        if field == "building":
            previous = BUILDING_LABELS.get(previous)
            proposed = BUILDING_LABELS.get(proposed)
        rows.append(
            DiffRow(
                label=FIELD_LABELS[field],
                before=fmt_value(previous),
                after=fmt_value(proposed),
            )
        )
    rows.extend(
        entry_diff_rows(
            change.club,
            before.get("entries", []),
            payload.get("entries", before.get("entries", [])),
        )
    )
    return rows


downtime_action_update = ChangeKind(
    key="downtime_action_update",
    label="Update downtime action",
    feature="downtime",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(downtime_action_update)
