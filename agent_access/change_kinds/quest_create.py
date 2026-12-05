"""The quest_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .quest import (
    FIELDS,
    _date_iso,
    full_snapshot,
    open_name_clash,
    quest_fields,
    replace_requirements,
    replace_rewards,
    requirement_diff_rows,
    reward_diff_rows,
    requirements_snapshot,
    rewards_snapshot,
    validate_description,
    validate_dates,
    validate_limits,
    validate_name,
    validate_rewards,
    validate_requirements,
)


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of the quest fields.

    - Rejects unknown keys
    - Name required (200 max), description (5000 max)
    - Parses start/end dates; end not before start
    - Limits: max_completions, max_per_character blank or >= 1
    - Requirements: list of {item_id|item_ref, quantity} (>= 1), at least one, no duplicates
    - Rewards: list of {item_id|item_ref?, quantity, coins} - each row needs item or coins>=1, at least one
    - Refuses if an open quest in the club already has this name (case-insensitive)
    """
    unknown = set(raw.keys()) - set(FIELDS) - {"requirements", "rewards"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    name = validate_name(raw.get("name"))
    description = validate_description(raw.get("description"))
    start_date, end_date = validate_dates(raw.get("start_date"), raw.get("end_date"))
    max_completions, max_per_character = validate_limits(
        raw.get("max_completions"), raw.get("max_per_character")
    )
    requirements = validate_requirements(club, raw.get("requirements", []))
    rewards = validate_rewards(club, raw.get("rewards", []))

    if not requirements:
        raise ChangeInvalid(
            "At least one requirement is required.",
            errors={"requirements": "At least one requirement is required."},
        )
    if not rewards:
        raise ChangeInvalid(
            "At least one reward is required.",
            errors={"rewards": "At least one reward is required."},
        )

    clash = open_name_clash(club, name)
    if clash is not None:
        raise ChangeInvalid(
            f"An open quest with this name already exists (id={clash.pk})",
            errors={
                "name": f"An open quest with this name already exists (id={clash.pk})"
            },
        )

    return {
        "name": name,
        "description": description,
        "start_date": _date_iso(start_date),
        "end_date": _date_iso(end_date),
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
    from quests.models import Quest

    fields = {k: change.effective_payload[k] for k in FIELDS}

    clash = open_name_clash(change.club, fields["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An open quest with this name already exists (id={clash.pk})"
        )

    quest = Quest.objects.create(club=change.club, **fields)
    replace_requirements(quest, change.effective_payload["requirements"])
    replace_rewards(quest, change.effective_payload["rewards"])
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
        Quest.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=change.target_id)
        .first()
    )
    if quest is None:
        raise ChangeNotUndoable("The quest no longer exists")

    if quest_fields(quest) != {k: change.applied[k] for k in FIELDS}:
        raise ChangeNotUndoable("The quest was edited after it was created")

    if requirements_snapshot(quest) != change.applied.get("requirements", []):
        raise ChangeNotUndoable("The requirements were changed after it was created")

    if rewards_snapshot(quest) != change.applied.get("rewards", []):
        raise ChangeNotUndoable("The rewards were changed after it was created")

    if quest.completions.exists():
        raise ChangeNotUndoable("The quest was completed since it was created")

    quest.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field plus requirement and reward rows; before is "—" for a new quest."""
    rows = []
    payload = change.effective_payload or {}
    labels = {
        "name": "Name",
        "description": "Description",
        "start_date": "Start date",
        "end_date": "End date",
        "max_completions": "Max completions",
        "max_per_character": "Max per character",
    }
    for field in FIELDS:
        value = payload.get(field)
        rows.append(DiffRow(label=labels[field], before="—", after=_fmt(value)))
    rows.extend(requirement_diff_rows(change.club, [], payload.get("requirements", [])))
    rows.extend(reward_diff_rows(change.club, [], payload.get("rewards", [])))
    return rows


def _fmt(value):
    if value is None or value == "":
        return "—"
    return str(value)


quest_create = ChangeKind(
    key="quest_create",
    label="Create quest",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(quest_create)
