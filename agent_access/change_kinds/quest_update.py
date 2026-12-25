"""The quest_update change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .downtime_action import (
    BUILDING_LABELS,
    _parse_date,
    fields_match,
    validate_building,
    validate_dates,
    validate_description,
    validate_name,
)
from .quest import (
    CREATE_FIELDS,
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
    "building",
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
    "building": "Building",
    "description": "Description",
    "start_date": "Start date",
    "end_date": "End date",
    "max_completions": "Max completions",
    "max_per_character": "Max per character",
    "requirements": "Requirements",
    "rewards": "Rewards",
}

# Lowercase labels for the Summary column of the Proposed changes list.
SUMMARY_LABELS = {key: value.lower() for key, value in FIELD_LABELS.items()}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict: name plus the fields to change.

    - Rejects unknown keys
    - Name required (200 max) and identifies the quest (case-insensitive)
    - Accepts named fields to change: description, start_date, end_date,
      max_completions, max_per_character, requirements, rewards
    - Validates each field; end not before start (merged with existing values)
    - `requirements`/`rewards` replace the whole list when present
    - At least one field must be provided

    Collects all errors and raises once with errors dict.
    """
    errors = {}

    unknown = set(raw.keys()) - set(CREATE_FIELDS) - {"name", "requirements", "rewards"}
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

    provided = [field for field in EDITABLE if field in raw]
    if not provided:
        message = (
            "At least one of building, description, start_date, end_date, "
            "max_completions, max_per_character, requirements or rewards "
            "must be provided."
        )
        errors["__all__"] = message

    cleaned = {}
    if name:
        cleaned["name"] = name

    if "building" in raw:
        try:
            cleaned["building"] = validate_building(raw["building"])
        except ChangeInvalid as exc:
            errors["building"] = str(exc)

    if "description" in raw:
        try:
            cleaned["description"] = validate_description(raw["description"])
        except ChangeInvalid as exc:
            errors["description"] = str(exc)

    start_date = quest.start_date if quest else None
    end_date = quest.end_date if quest else None
    if "start_date" in raw:
        try:
            start_date = _parse_date(raw["start_date"])
            cleaned["start_date"] = _date_iso(start_date)
        except ChangeInvalid as exc:
            errors["start_date"] = str(exc)
    if "end_date" in raw:
        try:
            end_date = _parse_date(raw["end_date"])
            cleaned["end_date"] = _date_iso(end_date)
        except ChangeInvalid as exc:
            errors["end_date"] = str(exc)

    if quest and ("start_date" in raw or "end_date" in raw):
        try:
            validate_dates(start_date, end_date)
        except ChangeInvalid as exc:
            errors["end_date"] = str(exc)

    try:
        max_completions, max_per_character = validate_limits(
            raw.get("max_completions"), raw.get("max_per_character")
        )
    except ChangeInvalid as exc:
        # validate_limits raises with field-specific keys
        lim_errors = getattr(exc, "errors", {})
        if lim_errors:
            errors.update(lim_errors)
        else:
            errors["limits"] = str(exc)
        max_completions = max_per_character = None
    if "max_completions" in raw:
        cleaned["max_completions"] = max_completions
    if "max_per_character" in raw:
        cleaned["max_per_character"] = max_per_character

    if "requirements" in raw:
        try:
            cleaned["requirements"] = validate_requirements(club, raw["requirements"])
            if not cleaned["requirements"]:
                errors["requirements"] = "At least one requirement is required."
        except ChangeInvalid as exc:
            req_errors = getattr(exc, "errors", {})
            if req_errors:
                errors.update(req_errors)
            else:
                errors["requirements"] = str(exc)

    if "rewards" in raw:
        try:
            cleaned["rewards"] = validate_rewards(club, raw["rewards"])
            if not cleaned["rewards"]:
                errors["rewards"] = "At least one reward is required."
        except ChangeInvalid as exc:
            rew_errors = getattr(exc, "errors", {})
            if rew_errors:
                errors.update(rew_errors)
            else:
                errors["rewards"] = str(exc)

    if errors:
        # Include first error in message for backward compatibility with tests
        first_error = next(iter(errors.values()))
        raise ChangeInvalid(first_error, errors=errors)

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
    from django.utils import timezone

    from quests.models import Quest
    from quests.notices import notify_new_quest

    name = change.effective_payload["name"]
    quest = Quest.objects.for_club(change.club).filter(name__iexact=name).first()
    if quest is None:
        raise ChangeInvalid(f"No quest with name {name!r} in this club.")

    # Stale check: current fields, requirements and rewards must match the snapshot.
    current = full_snapshot(quest)
    if not fields_match(current, change.before):
        raise ChangeInvalid(
            "This quest changed since it was proposed. Open it again and re-propose.",
        )

    today = timezone.localdate()
    was_live = quest.is_live_on(today)
    for field, value in change.effective_payload.items():
        if field == "name":
            continue
        if field == "description":
            quest.description = value
        elif field == "building":
            quest.building = value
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
    if not was_live and quest.is_live_on(today):
        notify_new_quest(quest, exclude_user=actor)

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

    if not fields_match(quest_fields(quest), change.applied, details=("requirements", "rewards")):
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
        elif field == "building":
            quest.building = value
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


quest_update = ChangeKind(
    key="quest_update",
    label="Update quest",
    feature="quests",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(quest_update)
