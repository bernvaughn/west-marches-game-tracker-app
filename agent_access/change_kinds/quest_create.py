"""The quest_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .downtime_action import (
    BUILDING_LABELS,
    fields_match,
    validate_building,
    validate_dates,
    validate_description,
    validate_name,
)
from .quest import (
    CREATE_FIELDS,
    DEFAULT_BUILDING,
    FIELDS,
    _date_iso,
    open_name_clash,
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


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of the quest fields.

    - Rejects unknown keys
    - Name required (200 max), description (5000 max)
    - Parses start/end dates; end not before start
    - Limits: max_completions, max_per_character blank or >= 1
    - Requirements: list of {item_id|item_ref, quantity} (>= 1), at least one, no duplicates
    - Rewards: list of {item_id|item_ref?, quantity, coins} - each row needs
      item or coins>=1, at least one
    - Refuses if an open quest in the club already has this name (case-insensitive)

    Collects all errors and raises once with errors dict.
    """
    errors = {}

    unknown = set(raw.keys()) - set(CREATE_FIELDS) - {"requirements", "rewards"}
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"

    # Validate each section, collecting errors
    try:
        name = validate_name(raw.get("name"))
    except ChangeInvalid as exc:
        errors["name"] = str(exc)
        name = None

    try:
        description = validate_description(raw.get("description"))
    except ChangeInvalid as exc:
        errors["description"] = str(exc)
        description = None

    try:
        start_date, end_date = validate_dates(raw.get("start_date"), raw.get("end_date"))
    except ChangeInvalid as exc:
        errors["end_date"] = str(exc)
        start_date = end_date = None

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

    try:
        building = validate_building(raw.get("building"), default=DEFAULT_BUILDING)
    except ChangeInvalid as exc:
        errors["building"] = str(exc)
        building = None

    # Validate requirements and rewards - they now collect their own errors
    try:
        requirements = validate_requirements(club, raw.get("requirements", []))
    except ChangeInvalid as exc:
        req_errors = getattr(exc, "errors", {})
        if req_errors:
            errors.update(req_errors)
        else:
            errors["requirements"] = str(exc)
        requirements = []

    try:
        rewards = validate_rewards(club, raw.get("rewards", []))
    except ChangeInvalid as exc:
        rew_errors = getattr(exc, "errors", {})
        if rew_errors:
            errors.update(rew_errors)
        else:
            errors["rewards"] = str(exc)
        rewards = []

    # Check for empty requirements/rewards only if no other errors in those sections
    if not requirements and "requirements" not in errors:
        errors["requirements"] = "At least one requirement is required."
    if not rewards and "rewards" not in errors:
        errors["rewards"] = "At least one reward is required."

    # Check name clash only if name is valid
    if name:
        clash = open_name_clash(club, name)
        if clash is not None:
            errors["name"] = f"An open quest with this name already exists (id={clash.pk})"

    if errors:
        # Include first error in message for backward compatibility with tests
        first_error = next(iter(errors.values()))
        raise ChangeInvalid(first_error, errors=errors)

    return {
        "name": name,
        "building": building,
        "description": description or "",
        "start_date": _date_iso(start_date) if start_date else None,
        "end_date": _date_iso(end_date) if end_date else None,
        "max_completions": max_completions,
        "max_per_character": max_per_character,
        "requirements": requirements,
        "rewards": rewards,
    }


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new quest."""
    return {}


def apply(change, actor):
    """Create the Quest in the change's club, store `applied`, return it.

    Re-checks the open name clash (case-insensitive). A clash leaves the
    change pending. Requirements and rewards are stored after the quest is created.
    """
    from django.utils import timezone

    from quests.models import Quest
    from quests.notices import notify_new_quest

    fields = {k: change.effective_payload[k] for k in FIELDS}
    fields["building"] = change.effective_payload.get("building", DEFAULT_BUILDING)

    clash = open_name_clash(change.club, fields["name"])
    if clash is not None:
        raise ChangeInvalid(f"An open quest with this name already exists (id={clash.pk})")

    quest = Quest.objects.create(club=change.club, **fields)
    replace_requirements(quest, change.effective_payload["requirements"])
    replace_rewards(quest, change.effective_payload["rewards"])
    quest.refresh_from_db()
    if quest.is_live_on(timezone.localdate()):
        notify_new_quest(quest, exclude_user=actor)
    change.applied = quest_fields(quest) | {
        "requirements": requirements_snapshot(quest),
        "rewards": rewards_snapshot(quest),
    }
    return quest


def undo(change, actor) -> None:
    """Delete the quest if it is approved, exists, untouched, and unused.

    Refuses if the scalar fields, requirements, or rewards were changed after creation,
    or if the quest was completed.
    """
    from quests.models import Quest

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    quest = (
        Quest.objects.for_club(change.club).select_for_update().filter(pk=change.target_id).first()
    )
    if quest is None:
        raise ChangeNotUndoable("The quest no longer exists")

    if not fields_match(quest_fields(quest), change.applied, details=("requirements", "rewards")):
        raise ChangeNotUndoable("The quest was edited after it was created")

    if requirements_snapshot(quest) != change.applied.get("requirements", []):
        raise ChangeNotUndoable("The requirements were changed after it was created")

    if rewards_snapshot(quest) != change.applied.get("rewards", []):
        raise ChangeNotUndoable("The rewards were changed after it was created")

    if quest.completions.exists():
        raise ChangeNotUndoable("The quest was completed since it was created")

    quest.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field plus requirement and reward rows;
    before is "—" for a new quest."""
    rows = []
    payload = change.effective_payload or {}
    labels = {
        "name": "Name",
        "building": "Building",
        "description": "Description",
        "start_date": "Start date",
        "end_date": "End date",
        "max_completions": "Max completions",
        "max_per_character": "Max per character",
    }
    for field in CREATE_FIELDS:
        value = payload.get(field)
        if field == "building":
            value = BUILDING_LABELS.get(value or DEFAULT_BUILDING)
        rows.append(DiffRow(label=labels[field], before="—", after=fmt_value(value)))
    rows.extend(requirement_diff_rows(change.club, [], payload.get("requirements", [])))
    rows.extend(reward_diff_rows(change.club, [], payload.get("rewards", [])))
    return rows


quest_create = ChangeKind(
    key="quest_create",
    label="Create quest",
    feature="quests",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(quest_create)
