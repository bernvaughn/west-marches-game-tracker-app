"""The goal_create change kind."""

from django.db import transaction

from . import register
from .base import ChangeKind, ChangeNotUndoable, DiffRow, fail, note_unknown
from .edition_names import pending_payloads
from .goal import (
    FIELDS,
    check_has_need,
    clean_fields,
    clean_item_needs,
    clean_planned,
    diff_rows,
    goal_matches,
    replace_needs,
    reward_key,
    snapshot_goal,
    sync_planned,
)

ALLOWED = (*FIELDS, "item_needs", "planned_rewards")


def validate(club, raw: dict) -> dict:
    """Validate raw input and return the cleaned goal payload. Collects every error."""
    errors = {}
    note_unknown(raw, ALLOWED, errors)
    cleaned = clean_fields(raw, errors, creating=True)
    needs = clean_item_needs(club, raw.get("item_needs") or [], errors)
    if needs is not None:
        cleaned["item_needs"] = needs
        if not errors:
            check_has_need(cleaned["coins_needed"], cleaned["points_needed"], needs)
    planned = clean_planned(club, raw.get("planned_rewards") or [], None, errors)
    if planned is not None:
        cleaned["planned_rewards"] = planned
    if errors:
        fail(errors)
    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """Before state. Empty for a new goal."""
    return {}


def apply(change, actor):
    """Create the goal, its needs and its planned rewards. Stores `applied`."""
    from goals.models import ClubGoal

    payload = change.effective_payload
    fields = {field: payload[field] for field in FIELDS}
    with transaction.atomic():
        goal = ClubGoal.objects.create(club=change.club, created_by=actor, **fields)
        replace_needs(goal, payload["item_needs"])
        wanted = {reward_key(e) for e in payload["planned_rewards"]}
        if wanted:
            sync_planned(goal, wanted, set(), actor)
        change.applied = snapshot_goal(goal)
    return goal


def undo(change, actor) -> None:
    """Unplan the rewards and delete the goal when it is open, ungifted and unchanged."""
    from goals.models import ClubGoal
    from goals.rewards import unplan_reward

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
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
        if goal.gifts.exists():
            raise ChangeNotUndoable("The goal has gifts")
        if not goal_matches(goal, change.applied):
            raise ChangeNotUndoable("The goal was changed after it was created")
        for row in goal.rewards.filter(opened_at__isnull=True):
            unplan_reward(goal, row.pk)
        goal.delete()


def diff(change) -> list[DiffRow]:
    return diff_rows({}, change.effective_payload or {})


def _pending_clash(club, cleaned, exclude_ids) -> dict:
    name = (cleaned.get("name") or "").lower()
    if not name:
        return {}
    for _pk, _kind, payload in pending_payloads(club, ("goal_create",), exclude_ids):
        other = payload.get("name")
        if isinstance(other, str) and other.lower() == name:
            return {"name": "A pending proposal already creates a goal with this name."}
    return {}


goal_create = ChangeKind(
    key="goal_create",
    label="Create club goal",
    feature="goals",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
    pending_clash=_pending_clash,
)

register(goal_create)
