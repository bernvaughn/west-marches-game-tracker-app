"""The downtime_action_retire change kind."""

from django.utils import timezone

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import (
    FIELDS,
    _date_iso,
    _parse_date,
    find_action,
    validate_name,
)

FIELD_LABELS = {
    "name": "Name",
    "end_date": "End date",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus end_date.

    - Rejects unknown keys
    - Name required (200 max) and identifies the action (case-insensitive)
    - end_date optional; defaults to today when omitted
    - End not before the action's start date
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

    end_date = _parse_date(raw.get("end_date"))
    if end_date is None:
        end_date = timezone.localdate()
    if action.start_date and end_date < action.start_date:
        raise ChangeInvalid(
            "The end date must not be before the start date.",
            errors={"end_date": "The end date must not be before the start date."},
        )

    return {"name": name, "end_date": _date_iso(end_date)}


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot of the action's current end_date."""
    action = find_action(club, cleaned["name"])
    return {"end_date": _date_iso(action.end_date)} if action else {}


def apply(change, actor):
    """Set the action's end_date (never deletes it), store `applied`, return it.

    Refuses (ChangeInvalid) if the action's end_date no longer matches the
    snapshot taken at proposal time ("changed since proposal").
    """
    from downtime.models import DowntimeAction

    name = change.effective_payload["name"]
    action = DowntimeAction.objects.for_club(change.club).filter(name__iexact=name).first()
    if action is None:
        raise ChangeInvalid(f"No downtime action with name {name!r} in this club.")

    # Stale check: current end_date must match the snapshot taken at proposal.
    if _date_iso(action.end_date) != change.before.get("end_date"):
        raise ChangeInvalid(
            "This action changed since it was proposed. Open it again and re-propose.",
        )

    action.end_date = _parse_date(change.effective_payload["end_date"])
    action.save()

    change.applied = {"end_date": _date_iso(action.end_date)}
    change.target = action
    return action


def undo(change, actor) -> None:
    """Restore the prior end_date if the action exists and is untouched."""
    from downtime.models import DowntimeAction

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    name = change.effective_payload["name"]
    action = DowntimeAction.objects.for_club(change.club).filter(name__iexact=name).first()
    if action is None:
        raise ChangeNotUndoable("The action no longer exists")

    if _date_iso(action.end_date) != change.applied.get("end_date"):
        raise ChangeNotUndoable("The action was edited after it was retired")

    if action.entries.exists():
        raise ChangeNotUndoable("The action has entries")

    action.end_date = _parse_date(change.before.get("end_date"))
    action.save()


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


downtime_action_retire = ChangeKind(
    key="downtime_action_retire",
    label="Retire downtime action",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(downtime_action_retire)
