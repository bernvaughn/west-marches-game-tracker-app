"""The downtime_action_create change kind."""

from django.core.exceptions import ValidationError
from django.db import transaction

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .downtime_action import (
    BUILDING_LABELS,
    CREATE_FIELDS,
    DEFAULT_BUILDING,
    FIELDS,
    _date_iso,
    active_name_clash,
    clean_adventure,
    entry_diff_rows,
    full_snapshot,
    replace_entries,
    service_errors,
    snapshot_mismatch,
    tree_diff_rows,
    validate_building,
    validate_cost,
    validate_dates,
    validate_description,
    validate_entries,
    validate_name,
)


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of the action fields.

    - Rejects unknown keys
    - Name required (200 max), description (5000 max), cost int >= 1 (default 1)
    - Parses start/end dates; end not before start
    - `entries` is validated and always present in the cleaned dict (default [])
    - Refuses if an active action in the club already has this name (case-insensitive)
    """
    unknown = set(raw.keys()) - set(CREATE_FIELDS) - {"entries", "adventure"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))
    building = validate_building(raw.get("building"), default=DEFAULT_BUILDING)
    description = validate_description(raw.get("description"))
    cost = raw.get("cost", 1)
    if cost is None:
        cost = 1
    cost = validate_cost(cost)
    start_date, end_date = validate_dates(raw.get("start_date"), raw.get("end_date"))
    entries = validate_entries(club, raw.get("entries", []))
    adventure = None
    if "adventure" in raw:
        if entries:
            message = "An adventure cannot be combined with plain rewards. Send entries: []."
            raise ChangeInvalid(message, errors={"entries": message})
        adventure = clean_adventure(club, raw["adventure"])

    clash = active_name_clash(club, name)
    if clash is not None:
        raise ChangeInvalid(
            f"An active downtime action with this name already exists (id={clash.pk})",
            errors={
                "name": f"An active downtime action with this name already exists (id={clash.pk})"
            },
        )

    cleaned = {
        "name": name,
        "building": building,
        "description": description,
        "cost": cost,
        "start_date": _date_iso(start_date),
        "end_date": _date_iso(end_date),
        "entries": entries,
    }
    if adventure is not None:
        cleaned["adventure"] = adventure
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new action."""
    return {}


def apply(change, actor):
    """Create the DowntimeAction in the change's club, store `applied`, return it.

    Re-checks the active name clash (case-insensitive). A clash leaves the
    change pending. Entries are stored after the action is created.
    """
    from downtime.models import DowntimeAction

    fields = {k: change.effective_payload[k] for k in FIELDS}
    fields["building"] = change.effective_payload.get("building", DEFAULT_BUILDING)

    clash = active_name_clash(change.club, fields["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An active downtime action with this name already exists (id={clash.pk})"
        )

    adventure = change.effective_payload.get("adventure")
    with transaction.atomic():
        action = DowntimeAction.objects.create(club=change.club, **fields)
        replace_entries(action, change.effective_payload["entries"])
        if adventure is not None:
            from downtime.adventure.tree import save_tree

            try:
                save_tree(action, adventure)
            except ValidationError as err:
                raise ChangeInvalid(service_errors(err)) from err
        change.applied = full_snapshot(action)
    return action


def undo(change, actor) -> None:
    """Delete the action if it is approved, exists, untouched, and unused.

    Refuses if the scalar fields or the entries were changed after creation,
    or if the action was used (has results).
    """
    from downtime.models import DowntimeAction

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    action = (
        DowntimeAction.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=change.target_id)
        .first()
    )
    if action is None:
        raise ChangeNotUndoable("The action no longer exists")

    mismatch = snapshot_mismatch(full_snapshot(action), change.applied)
    if mismatch == "fields":
        raise ChangeNotUndoable("The action was edited after it was created")
    if mismatch == "entries":
        raise ChangeNotUndoable("The entries were changed after it was created")
    if mismatch == "adventure":
        raise ChangeNotUndoable("The adventure was changed after it was created")

    if action.results.exists() or action.runs.exists():
        raise ChangeNotUndoable("The action was used since it was created")

    action.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field plus the reward table; before is "—" for a new action."""
    rows = []
    payload = change.effective_payload or {}
    labels = {
        "name": "Name",
        "building": "Building",
        "description": "Description",
        "cost": "Cost (points)",
        "start_date": "Start date",
        "end_date": "End date",
    }
    for field in CREATE_FIELDS:
        value = payload.get(field)
        if field == "building":
            value = BUILDING_LABELS.get(value or DEFAULT_BUILDING)
        rows.append(DiffRow(label=labels[field], before="—", after=fmt_value(value)))
    rows.extend(entry_diff_rows(change.club, [], payload.get("entries", [])))
    rows.extend(tree_diff_rows(None, payload.get("adventure")))
    return rows


downtime_action_create = ChangeKind(
    key="downtime_action_create",
    label="Create downtime action",
    feature="downtime",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(downtime_action_create)
