"""The quest_retire change kind."""

from django.utils import timezone

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import (
    _parse_date,
    validate_name,
)
from .quest import (
    FIELDS,
    _date_iso,
    find_quest,
)

FIELD_LABELS = {
    "name": "Name",
    "end_date": "End date",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus end_date.

    - Rejects unknown keys
    - Name required (200 max) and identifies the quest (case-insensitive)
    - end_date optional; defaults to today when omitted
    - End not before the quest's start date

    Collects all errors and raises once with errors dict.
    """
    errors = {}

    unknown = set(raw.keys()) - set(FIELDS)
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"

    try:
        name = validate_name(raw.get("name"))
    except ChangeInvalid as exc:
        errors["name"] = str(exc)
        name = None

    quest = None
    if name:
        quest = find_quest(club, name)
        if quest is None:
            errors["name"] = f"No quest with name {name!r} in this club."

    end_date = None
    if "end_date" in raw:
        try:
            end_date = _parse_date(raw.get("end_date"))
        except ChangeInvalid as exc:
            errors["end_date"] = str(exc)
    if end_date is None:
        end_date = timezone.localdate()

    if quest and quest.start_date and end_date < quest.start_date:
        errors["end_date"] = "The end date must not be before the start date."

    if errors:
        # Include first error in message for backward compatibility with tests
        first_error = next(iter(errors.values()))
        raise ChangeInvalid(first_error, errors=errors)

    return {"name": name, "end_date": _date_iso(end_date)}


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot of the quest's current end_date."""
    quest = find_quest(club, cleaned["name"])
    return {"end_date": _date_iso(quest.end_date)} if quest else {}


def apply(change, actor):
    """Set the quest's end_date (never deletes it), store `applied`, return it.

    Refuses (ChangeInvalid) if the quest's end_date no longer matches the
    snapshot taken at proposal time ("changed since proposal").
    """
    from quests.models import Quest

    name = change.effective_payload["name"]
    quest = Quest.objects.for_club(change.club).filter(name__iexact=name).first()
    if quest is None:
        raise ChangeInvalid(f"No quest with name {name!r} in this club.")

    # Stale check: current end_date must match the snapshot taken at proposal.
    if _date_iso(quest.end_date) != change.before.get("end_date"):
        raise ChangeInvalid(
            "This quest changed since it was proposed. Open it again and re-propose.",
        )

    quest.end_date = _parse_date(change.effective_payload["end_date"])
    quest.save()

    change.applied = {"end_date": _date_iso(quest.end_date)}
    change.target = quest
    return quest


def undo(change, actor) -> None:
    """Restore the prior end_date if the quest exists and is untouched."""
    from quests.models import Quest

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    name = change.effective_payload["name"]
    quest = Quest.objects.for_club(change.club).filter(name__iexact=name).first()
    if quest is None:
        raise ChangeNotUndoable("The quest no longer exists")

    if _date_iso(quest.end_date) != change.applied.get("end_date"):
        raise ChangeNotUndoable("The quest was edited after it was retired")

    # Completions do not matter: retire never touches them.
    quest.end_date = _parse_date(change.before.get("end_date"))
    quest.save()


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


quest_retire = ChangeKind(
    key="quest_retire",
    label="Retire quest",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(quest_retire)
