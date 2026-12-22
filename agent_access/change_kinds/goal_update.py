"""The goal_update change kind."""

from django.db import transaction

from . import register
from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotUndoable,
    DiffRow,
    fail,
    is_whole,
    note_unknown,
)
from .goal import (
    FIELDS,
    LOCKED_MESSAGE,
    NEED_FIELDS,
    check_has_need,
    clean_fields,
    clean_item_needs,
    clean_planned,
    diff_rows,
    goal_matches,
    planned_keys,
    replace_needs,
    reward_key,
    snapshot_goal,
    sync_planned,
)

CHANGEABLE = (*FIELDS, "item_needs", "planned_rewards")


def _find(club, goal_id):
    from goals.models import ClubGoal

    return ClubGoal.objects.for_club(club).filter(pk=goal_id).first()


def validate(club, raw: dict) -> dict:
    """Validate goal_id plus any subset of the goal fields, needs and planned rewards."""
    errors = {}
    note_unknown(raw, ("goal_id", *CHANGEABLE), errors)
    goal = None
    if not is_whole(raw.get("goal_id")):
        errors["goal_id"] = "goal_id is required and must be a whole number."
    else:
        goal = _find(club, raw["goal_id"])
        if goal is None:
            errors["goal_id"] = f"Unknown goal id {raw['goal_id']}."
        elif goal.status != goal.Status.OPEN:
            errors["goal_id"] = "Only an open goal can be changed."
    if not [f for f in CHANGEABLE if f in raw]:
        errors["__all__"] = "Send at least one field to change."

    cleaned = {"goal_id": raw.get("goal_id")}
    cleaned.update(clean_fields(raw, errors, creating=False))
    needs = None
    if "item_needs" in raw:
        needs = clean_item_needs(club, raw["item_needs"], errors)
        if needs is not None:
            cleaned["item_needs"] = needs
    if goal is not None and any(f in raw for f in NEED_FIELDS) and goal.gifts.exists():
        errors["needs"] = LOCKED_MESSAGE
    if "planned_rewards" in raw:
        planned = clean_planned(club, raw["planned_rewards"], goal, errors)
        if planned is not None:
            cleaned["planned_rewards"] = planned
    if goal is not None and not errors:
        coins = cleaned.get("coins_needed", goal.coins_needed)
        points = cleaned.get("points_needed", goal.points_needed)
        items = cleaned["item_needs"] if needs is not None else list(goal.item_needs.all())
        check_has_need(coins, points, items)
    if errors:
        fail(errors)
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    goal = _find(club, cleaned.get("goal_id"))
    return snapshot_goal(goal) if goal is not None else {}


def _lock_open(club, goal_id):
    from goals.models import ClubGoal

    goal = ClubGoal.objects.for_club(club).select_for_update().filter(pk=goal_id).first()
    if goal is None:
        raise ChangeInvalid("The goal no longer exists")
    if goal.status != ClubGoal.Status.OPEN:
        raise ChangeInvalid("Only an open goal can be changed.")
    return goal


def apply(change, actor):
    """Update the goal. Re-checks that it is open and that the needs are not locked."""
    payload = change.effective_payload
    with transaction.atomic():
        goal = _lock_open(change.club, payload["goal_id"])
        if any(f in payload for f in NEED_FIELDS) and goal.gifts.exists():
            raise ChangeInvalid(LOCKED_MESSAGE)
        changed = [f for f in FIELDS if f in payload]
        for field in changed:
            setattr(goal, field, payload[field])
        if changed:
            goal.save(update_fields=changed)
        if "item_needs" in payload:
            replace_needs(goal, payload["item_needs"])
        if "planned_rewards" in payload:
            wanted = {reward_key(e) for e in payload["planned_rewards"]}
            sync_planned(goal, wanted, planned_keys(goal), actor)
        change.applied = snapshot_goal(goal)
    return goal


def undo(change, actor) -> None:
    """Restore the recorded state when the goal is open and unchanged since apply."""
    from goals.models import ClubGoal

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    before = change.before
    with transaction.atomic():
        goal = (
            ClubGoal.objects.for_club(change.club)
            .select_for_update()
            .filter(pk=change.target_id)
            .first()
        )
        if goal is None:
            raise ChangeNotUndoable("The goal no longer exists")
        if goal.status != ClubGoal.Status.OPEN:
            raise ChangeNotUndoable("The goal is no longer open")
        if not goal_matches(goal, change.applied):
            raise ChangeNotUndoable("The goal was changed after this change")
        now = snapshot_goal(goal)
        needs_differ = now["needs"] != before["needs"] or any(
            now["fields"][f] != before["fields"][f] for f in ("coins_needed", "points_needed")
        )
        if needs_differ and goal.gifts.exists():
            raise ChangeNotUndoable(LOCKED_MESSAGE)
        for field, value in before["fields"].items():
            setattr(goal, field, value)
        goal.save(update_fields=list(before["fields"]))
        replace_needs(goal, before["needs"])
        try:
            sync_planned(goal, set(before["planned"]), set(now["planned"]), actor)
        except ChangeInvalid as err:
            raise ChangeNotUndoable(f"The old rewards cannot be planned again: {err}") from err


def diff(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = change.before or {}
    name = before.get("fields", {}).get("name", f"#{payload.get('goal_id')}")
    return [DiffRow("Goal", name, name), *diff_rows(before, payload)]


goal_update = ChangeKind(
    key="goal_update",
    label="Update club goal",
    feature="goals",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(goal_update)
