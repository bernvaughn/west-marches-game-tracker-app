"""The downtime_action_update change kind."""

from django.core.exceptions import ValidationError
from django.db import transaction

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .downtime_action import (
    BUILDING_LABELS,
    CREATE_FIELDS,
    _date_iso,
    _parse_date,
    clean_adventure,
    entry_diff_rows,
    find_action,
    full_snapshot,
    replace_entries,
    restore_tree,
    service_errors,
    snapshot_mismatch,
    tree_diff_rows,
    tree_ids,
    validate_building,
    validate_cost,
    validate_dates,
    validate_description,
    validate_entries,
    validate_name,
)

EDITABLE = [
    "building",
    "description",
    "cost",
    "start_date",
    "end_date",
    "entries",
    "adventure",
]

FIELD_LABELS = {
    "name": "Name",
    "building": "Building",
    "description": "Description",
    "cost": "Cost (points)",
    "start_date": "Start date",
    "end_date": "End date",
    "entries": "Rewards",
    "adventure": "Adventure",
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
    unknown = set(raw.keys()) - set(CREATE_FIELDS) - {"name", "entries", "adventure"}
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

    if "adventure" in raw or (cleaned.get("entries") and action.is_adventure):
        _check_exclusive(action, raw, cleaned)
    if "adventure" in raw:
        cleaned["adventure"] = clean_adventure(action, raw["adventure"])

    return cleaned


def _check_exclusive(action, raw, cleaned):
    """Plain rewards and an adventure never coexist."""
    if cleaned.get("entries"):
        message = "An adventure cannot be combined with plain rewards."
    elif "entries" not in raw and action.plain_entries().exists():
        message = (
            "This action has plain rewards. Send entries: [] to replace them with an adventure."
        )
    else:
        return
    raise ChangeInvalid(message, errors={"entries": message})


def snapshot(club, cleaned: dict) -> dict:
    """Current field values of the action, including its reward table."""
    action = find_action(club, cleaned["name"])
    if action is None:
        return {}
    return full_snapshot(action)


def apply(change, actor):
    """Update the named fields of the action, store `applied`, return it.

    Refuses (ChangeInvalid) if the action's current fields or reward table no
    longer match the snapshot taken at proposal time ("changed since proposal").
    Entries are replaced when present in the payload.
    """
    from downtime.models import DowntimeAction

    name = change.effective_payload["name"]
    with transaction.atomic():
        action = (
            DowntimeAction.objects.for_club(change.club)
            .select_for_update()
            .filter(name__iexact=name)
            .first()
        )
        if action is None:
            raise ChangeInvalid(f"No downtime action with name {name!r} in this club.")

        if snapshot_mismatch(full_snapshot(action), change.before) is not None:
            raise ChangeInvalid(
                "This action changed since it was proposed. Open it again and re-propose.",
            )

        _set_fields(action, change.effective_payload)
        action.save()
        if "entries" in change.effective_payload:
            replace_entries(action, change.effective_payload["entries"])
        if "adventure" in change.effective_payload:
            from downtime.adventure.tree import save_tree

            try:
                save_tree(action, change.effective_payload["adventure"])
            except ValidationError as err:
                raise ChangeInvalid(service_errors(err)) from err

        change.applied = full_snapshot(action)
        change.target = action
    return action


def _set_fields(action, values):
    for field, value in values.items():
        if field in ("description", "building", "cost"):
            setattr(action, field, value)
        elif field in ("start_date", "end_date"):
            setattr(action, field, _parse_date(value))


def undo(change, actor) -> None:
    """Restore the snapshot if the action exists and is untouched.

    Refuses if the scalar fields or the entries differ from `applied`, or if
    any result points at a current entry ("used since"). Restores the scalar
    fields and recreates the reward table from `before["entries"]`.
    """

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    with transaction.atomic():
        _undo(change)


def _undo(change):
    from downtime.models import DowntimeAction, DowntimeResult

    name = change.effective_payload["name"]
    query = DowntimeAction.objects.for_club(change.club).select_for_update()
    action = None
    if change.target_id:
        action = query.filter(pk=change.target_id).first()
    if action is None:
        action = query.filter(name__iexact=name).first()
    if action is None:
        raise ChangeNotUndoable("The action no longer exists")

    current = full_snapshot(action)
    mismatch = snapshot_mismatch(current, change.applied)
    if mismatch == "fields":
        raise ChangeNotUndoable("The action was edited after it was updated")
    if mismatch == "entries":
        raise ChangeNotUndoable("The entries were changed after it was updated")
    if mismatch == "adventure":
        raise ChangeNotUndoable("The adventure was changed after it was updated")

    entry_ids = list(action.plain_entries().values_list("id", flat=True))
    if DowntimeResult.objects.filter(entry_id__in=entry_ids).exists():
        raise ChangeNotUndoable("The action was used since it was updated")

    before_tree = change.before.get("adventure")
    applied_tree = change.applied.get("adventure")
    if before_tree != applied_tree:
        removed = tree_ids(applied_tree)["entry"] - tree_ids(before_tree)["entry"]
        if removed and DowntimeResult.objects.filter(entry_id__in=removed).exists():
            raise ChangeNotUndoable("A result won an adventure reward that undo would remove")

    _set_fields(action, {k: v for k, v in change.before.items() if k != "name"})
    action.save()

    if before_tree is None:
        if applied_tree is not None:
            from downtime.adventure.tree import clear_tree

            try:
                clear_tree(action)
            except ValidationError as err:
                raise ChangeNotUndoable(service_errors(err)) from err
        replace_entries(action, change.before.get("entries", []))
    else:
        if before_tree != applied_tree:
            restore_tree(action, before_tree, applied_tree)
        replace_entries(action, [])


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
    after_entries = payload.get("entries", before.get("entries", []))
    if after_entries or not (payload.get("adventure") or before.get("adventure")):
        rows.extend(entry_diff_rows(change.club, before.get("entries", []), after_entries))
    elif before.get("entries"):
        rows.extend(
            row._replace(after="Replaced by the adventure.")
            for row in entry_diff_rows(change.club, before["entries"], [])
        )
    rows.extend(
        tree_diff_rows(before.get("adventure"), payload.get("adventure", before.get("adventure")))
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
