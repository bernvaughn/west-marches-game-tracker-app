"""The downtime_action_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import (
    FIELDS,
    _date_iso,
    action_fields,
    active_name_clash,
    validate_cost,
    validate_dates,
    validate_description,
    validate_name,
)


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of the 5 action fields.

    - Rejects unknown keys
    - Name required (200 max), description (5000 max), cost int >= 1 (default 1)
    - Parses start/end dates; end not before start
    - Refuses if an active action in the club already has this name (case-insensitive)
    """
    unknown = set(raw.keys()) - set(FIELDS)
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))
    description = validate_description(raw.get("description"))
    cost = raw.get("cost", 1)
    if cost is None:
        cost = 1
    cost = validate_cost(cost)
    start_date, end_date = validate_dates(raw.get("start_date"), raw.get("end_date"))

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
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new action."""
    return {}


def apply(change, actor):
    """Create the DowntimeAction in the change's club, store `applied`, return it.

    Re-checks the active name clash (case-insensitive). A clash leaves the
    change pending.
    """
    from downtime.models import DowntimeAction

    fields = {k: change.effective_payload[k] for k in FIELDS}

    clash = active_name_clash(change.club, fields["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An active downtime action with this name already exists (id={clash.pk})"
        )

    action = DowntimeAction.objects.create(club=change.club, **fields)
    change.applied = action_fields(action)
    return action


def undo(change, actor) -> None:
    """Delete the action if it is approved, exists, untouched, and has no entries."""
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

    if action_fields(action) != change.applied:
        raise ChangeNotUndoable("The action was edited after it was created")

    if action.entries.exists():
        raise ChangeNotUndoable("The action has entries")

    action.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field; before is "—" for a new action."""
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
