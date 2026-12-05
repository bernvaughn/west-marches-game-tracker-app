"""The quest_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .downtime_action import (
    _parse_date,
    validate_dates,
    validate_description,
    validate_name,
)
from .quest import (
    FIELDS,
    _date_iso,
    find_quest,
    full_snapshot,
    quest_fields,
    replace_requirements,
    replace_rewards,
    requirement_diff_rows,
    requirements_snapshot,
    reward_diff_rows,
    rewards_snapshot,
    validate_limits,
    validate_requirements,
    validate_rewards,
)

EDITABLE = [
    "description",
    "start_date",
    "end_date",
    "max_completions",
    "max_per_character",
    "requirements",
    "rewards",
]

FIELD_LABELS = {
    "name": "Name",
    "description": "Description",
    "start_date": "Start date",
    "end_date": "End date",
    "max_completions": "Max completions",
    "max_per_character": "Max per character",
    "requirements": "Requirements",
    "rewards": "Rewards",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus the fields to change.

    - Rejects unknown keys
    - Name required (200 max) and identifies the quest (case-insensitive)
    - Accepts named fields to change: description, start_date, end_date,
      max_completions, max_per_character, requirements, rewards
    - Validates each field; end not before start (merged with existing values)
    - `requirements`/`rewards` replace the whole list when present
    - At least one field must be provided
    """
    unknown = set(raw.keys()) - set(FIELDS) - {"name", "requirements", "rewards"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))

    quest = find_quest(club, name)
    if quest is None:
        raise ChangeInvalid(
            f"No quest with name {name!r} in this club.",
            errors={"name": f"No quest with name {name!r} in this club."},
        )

    provided = [field for field in EDITABLE if field in raw]
    if not provided:
        message = (
            "At least one of description, start_date, end_date, "
            "max_completions, max_per_character, requirements or rewards "
            "must be provided."
        )
        raise ChangeInvalid(message, errors={"__all__": message})

    cleaned = {"name": name}

    if "description" in raw:
        cleaned["description"] = validate_description(raw["description"])

    start_date = quest.start_date
    if "start_date" in raw:
        start_date = _parse_date(raw["start_date"])
    end_date = quest.end_date
    if "end_date" in raw:
        end_date = _parse_date(raw["end_date"])
    validate_dates(start_date, end_date)
    if "start_date" in raw:
        cleaned["start_date"] = _date_iso(start_date)
    if "end_date" in raw:
        cleaned["end_date"] = _date_iso(end_date)

    max_completions, max_per_character = validate_limits(
        raw.get("max_completions"), raw.get("max_per_character")
    )
    if "max_completions" in raw:
        cleaned["max_completions"] = max_completions
    if "max_per_character" in raw:
        cleaned["max_per_character"] = max_per_character

    if "requirements" in raw:
        cleaned["requirements"] = validate_requirements(club, raw["requirements"])
        if not cleaned["requirements"]:
            raise ChangeInvalid(
                "At least one requirement is required.",
                errors={"requirements": "At least one requirement is required."},
            )

    if "rewards" in raw:
        cleaned["rewards"] = validate_rewards(club, raw["rewards"])
        if not cleaned["rewards"]:
            raise ChangeInvalid(
                "At least one reward is required.",
                errors={"rewards": "At least one reward is required."},
            )

    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Current field values of the quest, including its requirements and rewards."""
    quest = find_quest(club, cleaned["name"])
    if quest is None:
        return {}
    return full_snapshot(quest)


def apply(change, actor):
    """Update the named fields of the quest, store `applied`, return it.

    Refuses (ChangeInvalid) if the quest's current fields, requirements, or rewards no
    longer match the snapshot taken at proposal time ("changed since proposal").
    Requirements and rewards are replaced when present in the payload.
    """
    from quests.models import Quest

    name = change.effective_payload["name"]
    quest = Quest.objects.for_club(change.club).filter(name__iexact=name).first()
    if quest is None:
        raise ChangeInvalid(f"No quest with name {name!r} in this club.")

    # Stale check: current fields, requirements and rewards must match the snapshot.
    current = full_snapshot(quest)
    if current != change.before:
        raise ChangeInvalid(
            "This quest changed since it was proposed. Open it again and re-propose.",
        )

    for field, value in change.effective_payload.items():
        if field == "name":
            continue
        if field == "description":
            quest.description = value
        elif field == "start_date":
            quest.start_date = _parse_date(value)
        elif field == "end_date":
            quest.end_date = _parse_date(value)
        elif field == "max_completions":
            quest.max_completions = value
        elif field == "max_per_character":
            quest.max_per_character = value
        elif field == "requirements":
            replace_requirements(quest, value)
        elif field == "rewards":
            replace_rewards(quest, value)
    quest.save()

    change.applied = full_snapshot(quest)
    change.target = quest
    return quest


def undo(change, actor) -> None:
    """Restore the snapshot if the quest exists and is untouched.

    Refuses if the scalar fields, requirements, or rewards differ from `applied`,
    or if any completion exists ("completed since"). Restores the scalar
    fields and recreates the requirements and rewards from `before`.
    """
    from quests.models import Quest

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    name = change.effective_payload["name"]
    quest = Quest.objects.for_club(change.club).filter(name__iexact=name).first()
    if quest is None:
        raise ChangeNotUndoable("The quest no longer exists")

    if quest_fields(quest) != {k: change.applied[k] for k in FIELDS}:
        raise ChangeNotUndoable("The quest was edited after it was updated")

    if requirements_snapshot(quest) != change.applied.get("requirements", []):
        raise ChangeNotUndoable("The requirements were changed after it was updated")

    if rewards_snapshot(quest) != change.applied.get("rewards", []):
        raise ChangeNotUndoable("The rewards were changed after it was updated")

    if quest.completions.exists():
        raise ChangeNotUndoable("The quest was completed since it was updated")

    for field, value in change.before.items():
        if field == "name":
            continue
        if field == "description":
            quest.description = value
        elif field == "start_date":
            quest.start_date = _parse_date(value)
        elif field == "end_date":
            quest.end_date = _parse_date(value)
        elif field == "max_completions":
            quest.max_completions = value
        elif field == "max_per_character":
            quest.max_per_character = value
    quest.save()

    replace_requirements(quest, change.before.get("requirements", []))
    replace_rewards(quest, change.before.get("rewards", []))


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field plus requirement and reward rows:
    before = snapshot, after = payload."""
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
    rows.extend(
        requirement_diff_rows(
            change.club,
            before.get("requirements", []),
            payload.get("requirements", before.get("requirements", [])),
        )
    )
    rows.extend(
        reward_diff_rows(
            change.club,
            before.get("rewards", []),
            payload.get("rewards", before.get("rewards", [])),
        )
    )
    return rows


def _fmt(value):
    if value is None or value == "":
        return "—"
    return str(value)


quest_update = ChangeKind(
    key="quest_update",
    label="Update quest",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(quest_update)
