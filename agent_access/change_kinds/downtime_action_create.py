"""The downtime_action_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import (
    FIELDS,
    _date_iso,
    action_fields,
    active_name_clash,
    entries_snapshot,
    entry_diff_rows,
    replace_entries,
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
    unknown = set(raw.keys()) - set(FIELDS) - {"entries"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))
    description = validate_description(raw.get("description"))
    cost = raw.get("cost", 1)
    if cost is None:
        cost = 1
    cost = validate_cost(cost)
    start_date, end_date = validate_dates(raw.get("start_date"), raw.get("end_date"))
    entries = validate_entries(club, raw.get("entries", []))

    clash = active_name_clash(club, name)
    if clash is not None:
        raise ChangeInvalid(
            f"An active downtime action with this name already exists (id={clash.pk})",
            errors={
                "name": f"An active downtime action with this name already exists (id={clash.pk})"
            },
        )

    return {
        "name": name,
        "description": description,
        "cost": cost,
        "start_date": _date_iso(start_date),
        "end_date": _date_iso(end_date),
        "entries": entries,
    }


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

    clash = active_name_clash(change.club, fields["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An active downtime action with this name already exists (id={clash.pk})"
        )

    action = DowntimeAction.objects.create(club=change.club, **fields)
    replace_entries(action, change.effective_payload["entries"])
    change.applied = action_fields(action) | {"entries": entries_snapshot(action)}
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

    if action_fields(action) != {k: change.applied[k] for k in FIELDS}:
        raise ChangeNotUndoable("The action was edited after it was created")

    if entries_snapshot(action) != change.applied.get("entries", []):
        raise ChangeNotUndoable("The entries were changed after it was created")

    if action.results.exists():
        raise ChangeNotUndoable("The action was used since it was created")

    action.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field plus the reward table; before is "—" for a new action."""
    rows = []
    payload = change.effective_payload or {}
    labels = {
        "name": "Name",
        "description": "Description",
        "cost": "Cost (points)",
        "start_date": "Start date",
        "end_date": "End date",
    }
    for field in FIELDS:
        value = payload.get(field)
        rows.append(DiffRow(label=labels[field], before="—", after=_fmt(value)))
    rows.extend(entry_diff_rows(change.club, [], payload.get("entries", [])))
    return rows


def _fmt(value):
    if value is None or value == "":
        return "—"
    return str(value)


downtime_action_create = ChangeKind(
    key="downtime_action_create",
    label="Create downtime action",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(downtime_action_create)
