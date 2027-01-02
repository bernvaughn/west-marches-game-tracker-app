"""Give to a club goal: one transaction writes the ledger, the points and the gift rows."""

from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from accounts.features import feature_enabled
from downtime.services import DowntimeError
from downtime.services import award as award_points
from ledger.models import LedgerEntry
from ledger.services import LedgerError, LedgerService, Line
from play_sessions.core import club_today
from player_characters.life import act_block_reason
from player_characters.models import Character

from .models import ClubGoal, GoalGift, GoalGiftItem
from .notices import notify_goal_finished
from .progress import goal_is_full, goal_needs
from .rewards import open_planned


class GiveError(Exception):
    """A gift was refused. The text is plain language for the player."""


@dataclass(frozen=True)
class Capped:
    label: str
    asked: int
    given: int


@dataclass(frozen=True)
class GiftResult:
    gift: GoalGift
    capped: list
    finished: bool
    opened: tuple = ()


def goal_closed_reason(goal) -> str:
    """Why the goal takes no gift, or an empty string when it is open."""
    if goal.status == ClubGoal.Status.FINISHED:
        return "This goal is finished. It takes no more gifts."
    if goal.status != ClubGoal.Status.OPEN:
        return "This goal is closed. It takes no more gifts."
    return ""


def finish_if_full(goal) -> bool:
    """Finish the goal when every need is met. True only for the call that flips it."""
    if not goal_is_full(goal):
        return False
    rows = ClubGoal.objects.filter(pk=goal.pk, status=ClubGoal.Status.OPEN).update(
        status=ClubGoal.Status.FINISHED, finished_at=timezone.now()
    )
    return rows == 1


def _refuse(goal, character, by, points, items):
    if not feature_enabled(goal.club, "goals"):
        raise GiveError("Club goals are turned off in this club.")
    reason = goal_closed_reason(goal)
    if reason:
        raise GiveError(reason)
    if character.club_id != goal.club_id:
        raise GiveError("That character is not in this club.")
    owner = character.owner
    if by is None or owner.user_id != by.pk or owner.deactivated_at is not None:
        raise GiveError("You can give only from your own character.")
    reason = act_block_reason(character)
    if reason:
        raise GiveError(reason)
    if points > 0 and not feature_enabled(goal.club, "downtime"):
        raise GiveError("Downtime is off in this club, so points cannot be given.")


def give(goal, character, *, coins=0, items=None, points=0, by) -> GiftResult:
    items = {item: q for item, q in (items or {}).items() if q}
    if coins < 0 or points < 0 or any(q < 0 for q in items.values()):
        raise GiveError("Amounts cannot be below zero.")
    if not coins and not points and not items:
        raise GiveError("Enter something to give.")

    with transaction.atomic():
        goal = ClubGoal.objects.select_related("club").select_for_update().get(pk=goal.pk)
        character = (
            Character.objects.select_for_update()
            .select_related("owner", "club")
            .get(pk=character.pk)
        )
        _refuse(goal, character, by, points, items)

        needs = goal_needs(goal)
        coin_need = next((n for n in needs if n.kind == "coins"), None)
        point_need = next((n for n in needs if n.kind == "points"), None)
        item_need = {n.item.pk: n for n in needs if n.kind == "item"}
        for item in items:
            if item.pk not in item_need:
                raise GiveError(f"This goal does not need {item.name}.")

        capped = []

        def cap(label, asked, need):
            remaining = need.remaining if need else 0
            given = min(asked, remaining)
            if given < asked:
                capped.append(Capped(label, asked, given))
            return given

        give_coins = cap("Coins", coins, coin_need) if coins else 0
        give_points = cap("Downtime points", points, point_need) if points else 0
        give_items = {}
        for item, quantity in items.items():
            need = item_need[item.pk]
            got = cap(need.label, quantity, need)
            if got:
                give_items[item] = got
        if not (give_coins or give_points or give_items):
            raise GiveError("This goal already has everything you offered.")

        note = f"Club goal: {goal.name}"
        ledger_entry = None
        if give_coins or give_items:
            lines = [Line(item, -q) for item, q in give_items.items()]
            if give_coins:
                lines.insert(0, Line(coins=-give_coins))
            try:
                ledger_entry = LedgerService().record(
                    character, LedgerEntry.Kind.GOAL_GIFT, lines, note=note, actor=by
                )
            except LedgerError as exc:
                raise GiveError(str(exc)) from exc
        point_entry = None
        if give_points:
            try:
                (point_entry,) = award_points(
                    character,
                    -give_points,
                    note,
                    by=by,
                    kind="gift",
                    source=f"goal:{goal.pk}",
                )
            except DowntimeError as exc:
                raise GiveError(f"{character.name} does not have enough downtime points.") from exc

        gift = GoalGift.objects.create(
            goal=goal,
            character=character,
            coins=give_coins,
            points=give_points,
            ledger_entry=ledger_entry,
            point_entry=point_entry,
            created_by=by,
        )
        for item, quantity in give_items.items():
            GoalGiftItem.objects.create(gift=gift, item=item, quantity=quantity)
        finished = finish_if_full(goal)
        opened = ()
        if finished:
            opened = tuple(open_planned(goal, today=club_today(goal.club)))
            notify_goal_finished(goal, opened)
    return GiftResult(gift, capped, finished, opened)
