"""What a finished club goal opens: the waiting list, opening it, and what opened."""

from dataclasses import dataclass

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.features import feature_enabled
from accounts.permissions import is_club_admin
from downtime.models import DowntimeAction
from map.models import Location
from quests.models import Quest
from shops.models import Rotation, Shop
from shops.services import open_shops

from .models import ClubGoal, GoalReward

Kind = GoalReward.Kind
CANNOT_PLAN = "Something you picked cannot be planned. Reload the page and try again."
CANNOT_OPEN = "Something you picked cannot open. Reload the page and try again."


class RewardError(ValueError):
    """A refusal whose message is shown to the GM."""


@dataclass(frozen=True)
class WaitingReward:
    kind: str
    target: object
    key: str
    label: str
    name: str
    hint: str


def _waiting(kind, target, name, hint):
    return WaitingReward(kind, target, f"{kind}:{target.pk}", Kind(kind).label, name, hint)


def waiting_rewards(club, today) -> list[WaitingReward]:
    """Targets of this club that a goal can open today, for the features that are on."""
    rows = []
    if feature_enabled(club, "shops"):
        planned = GoalReward.objects.filter(opened_at__isnull=True, shop__isnull=False)
        shops = (
            Shop.objects.for_club(club)
            .exclude(pk__in=open_shops(club, today).values("pk"))
            .exclude(pk__in=planned.values("shop_id"))
        )
        for shop in shops.order_by("name", "pk"):
            rows.append(
                _waiting(Kind.SHOP, shop, shop.name, "Closed now. Opens today with no close date.")
            )
    for kind, feature, model in (
        (Kind.QUEST, "quests", Quest),
        (Kind.DOWNTIME, "downtime", DowntimeAction),
    ):
        if not feature_enabled(club, feature):
            continue
        upcoming = model.objects.for_club(club).filter(start_date__gt=today, held_by_goal=False)
        for obj in upcoming.order_by("start_date", "name", "pk"):
            if obj.end_date is not None and obj.end_date < today:
                continue
            hint = f"Starts {obj.start_date:%-d %b}. Starts today instead."
            rows.append(_waiting(kind, obj, obj.name, hint))
    if feature_enabled(club, "map"):
        locations = (
            Location.objects.for_club(club)
            .filter(revealed_to_club=False, tile__map__archived=False)
            .exclude(
                pk__in=GoalReward.objects.filter(
                    opened_at__isnull=True, location__isnull=False
                ).values("location_id")
            )
            .select_related("tile__map")
            .order_by("tile__map__name", "name", "pk")
        )
        for loc in locations:
            hint = f"On {loc.tile.map.name}. Every character in the club sees it on the map."
            rows.append(_waiting(Kind.LOCATION, loc, loc.name, hint))
    return rows


def open_rewards(goal, picks, by, *, today) -> list[GoalReward]:
    """Open every pick today for the whole club. All or nothing."""
    with transaction.atomic():
        locked = ClubGoal.objects.select_for_update().get(pk=goal.pk)
        if locked.status != ClubGoal.Status.FINISHED:
            raise RewardError("Only a finished goal can open rewards.")
        picks = list(dict.fromkeys(picks))
        if not picks:
            raise RewardError("Pick at least one reward to open.")
        waiting = {w.key: w for w in waiting_rewards(locked.club, today)}
        if any(p not in waiting for p in picks):
            raise RewardError(CANNOT_OPEN)
        made = []
        for key in picks:
            w = waiting[key]
            target = w.target
            if w.kind == Kind.SHOP:
                rotation = Rotation.objects.create(
                    club=locked.club, name=f"Opened by {locked.name}", open_date=today
                )
                rotation.shops.add(target)
                field = "shop"
            elif w.kind == Kind.LOCATION:
                target.revealed_to_club = True
                target.save(update_fields=["revealed_to_club"])
                field = "location"
            else:
                target.start_date = today
                target.save(update_fields=["start_date"])
                field = "quest" if w.kind == Kind.QUEST else "downtime_action"
            made.append(
                GoalReward.objects.create(goal=locked, kind=w.kind, opened_by=by, **{field: target})
            )
        return made


def _planned_ids(field):
    return GoalReward.objects.filter(opened_at__isnull=True, **{f"{field}__isnull": False}).values(
        f"{field}_id"
    )


def plannable_rewards(goal, today) -> list[WaitingReward]:
    """Targets of this club that a GM can plan on an open goal, for the features that are on."""
    club = goal.club
    rows = []
    if feature_enabled(club, "shops"):
        shops = (
            Shop.objects.for_club(club)
            .exclude(pk__in=open_shops(club, today).values("pk"))
            .exclude(pk__in=_planned_ids("shop"))
        )
        for shop in shops.order_by("name", "pk"):
            rows.append(
                _waiting(Kind.SHOP, shop, shop.name, "Closed now. Opens when the goal finishes.")
            )
    for kind, feature, model, field in (
        (Kind.QUEST, "quests", Quest, "quest"),
        (Kind.DOWNTIME, "downtime", DowntimeAction, "downtime_action"),
    ):
        if not feature_enabled(club, feature):
            continue
        objs = (
            model.objects.for_club(club)
            .filter(held_by_goal=False)
            .exclude(end_date__lt=today)
            .exclude(pk__in=_planned_ids(field))
        )
        for obj in objs.order_by("start_date", "name", "pk"):
            if obj.start_date is not None and obj.start_date > today:
                hint = f"Starts {obj.start_date:%-d %b}. Opens when the goal finishes."
            else:
                hint = "Live now. Planning hides it until the goal finishes."
            rows.append(_waiting(kind, obj, obj.name, hint))
    if feature_enabled(club, "map"):
        locations = (
            Location.objects.for_club(club)
            .filter(revealed_to_club=False, tile__map__archived=False)
            .exclude(pk__in=_planned_ids("location"))
            .select_related("tile__map")
            .order_by("tile__map__name", "name", "pk")
        )
        for loc in locations:
            hint = f"On {loc.tile.map.name}. Shows on the map when the goal finishes."
            rows.append(_waiting(Kind.LOCATION, loc, loc.name, hint))
    return rows


_FIELDS = {
    Kind.SHOP: "shop",
    Kind.QUEST: "quest",
    Kind.DOWNTIME: "downtime_action",
    Kind.LOCATION: "location",
}


def plan_rewards(goal, keys, by, *, today) -> list[GoalReward]:
    """Plan every pick to open when the goal finishes. All or nothing."""
    with transaction.atomic():
        locked = ClubGoal.objects.select_for_update().select_related("club").get(pk=goal.pk)
        if locked.status != ClubGoal.Status.OPEN:
            raise RewardError("Only an open goal can plan rewards.")
        keys = list(dict.fromkeys(keys))
        if not keys:
            raise RewardError("Pick at least one reward to plan.")
        plannable = {w.key: w for w in plannable_rewards(locked, today)}
        if any(k not in plannable for k in keys):
            raise RewardError(CANNOT_PLAN)
        now = timezone.now()
        made = []
        for key in keys:
            w = plannable[key]
            if w.kind in (Kind.QUEST, Kind.DOWNTIME):
                w.target.held_by_goal = True
                w.target.save(update_fields=["held_by_goal"])
            made.append(
                GoalReward.objects.create(
                    goal=locked,
                    kind=w.kind,
                    opened_at=None,
                    planned_at=now,
                    planned_by=by,
                    **{_FIELDS[w.kind]: w.target},
                )
            )
        return made


def can_make_action(user, goal) -> bool:
    """Whether this user can make a new downtime action for this goal."""
    return (
        goal.status == ClubGoal.Status.OPEN
        and feature_enabled(goal.club, "downtime")
        and is_club_admin(user, goal.club)
    )


def plan_new_action(goal, action, by) -> GoalReward:
    """Plan an action that the form already saved as held. Call inside its transaction."""
    locked = ClubGoal.objects.select_for_update().get(pk=goal.pk)
    if locked.status != ClubGoal.Status.OPEN:
        raise RewardError("Only an open goal can plan rewards.")
    now = timezone.now()
    return GoalReward.objects.create(
        goal=locked,
        kind=Kind.DOWNTIME,
        opened_at=None,
        planned_at=now,
        planned_by=by,
        downtime_action=action,
    )


def live_action_picks(goal, keys, today) -> list[WaitingReward]:
    """Picked downtime actions that players can start today."""
    wanted = set(keys)
    return [
        w
        for w in plannable_rewards(goal, today)
        if w.key in wanted and w.kind == Kind.DOWNTIME and w.target.is_live_on(today)
    ]


def unplan_reward(goal, reward_id) -> None:
    """Remove a planned reward from an open or closed goal and release its target."""
    with transaction.atomic():
        locked = ClubGoal.objects.select_for_update().get(pk=goal.pk)
        if locked.status not in (ClubGoal.Status.OPEN, ClubGoal.Status.CLOSED):
            raise RewardError("Only an open or closed goal can drop a planned reward.")
        row = (
            GoalReward.objects.filter(pk=reward_id, goal=locked, opened_at__isnull=True)
            .select_related("quest", "downtime_action")
            .first()
        )
        if row is None:
            raise RewardError("That planned reward is gone. Reload the page.")
        target = row.quest or row.downtime_action
        if target is not None:
            target.held_by_goal = False
            target.save(update_fields=["held_by_goal"])
        row.delete()


def open_planned(goal, *, today) -> list[GoalReward]:
    """Open every planned reward. Call inside the transaction that finishes the goal."""
    rows = list(
        goal.rewards.filter(opened_at__isnull=True)
        .select_related("shop", "quest", "downtime_action", "location")
        .order_by("planned_at", "pk")
    )
    now = timezone.now()
    for row in rows:
        row.opened_at = now
        row.save(update_fields=["opened_at"])
        if row.kind == Kind.SHOP:
            shop = row.shop
            if not open_shops(goal.club, today).filter(pk=shop.pk).exists():
                rotation = Rotation.objects.create(
                    club=goal.club, name=f"Opened by {goal.name}", open_date=today
                )
                rotation.shops.add(shop)
        elif row.kind == Kind.LOCATION:
            row.location.revealed_to_club = True
            row.location.save(update_fields=["revealed_to_club"])
        else:
            target = row.quest or row.downtime_action
            target.held_by_goal = False
            fields = ["held_by_goal"]
            if target.start_date is not None and target.start_date > today:
                target.start_date = today
                fields.append("start_date")
            target.save(update_fields=fields)
    return rows


def planned_rewards(goal) -> list[dict]:
    rows = (
        goal.rewards.filter(opened_at__isnull=True)
        .select_related("shop", "quest", "downtime_action", "location")
        .order_by("planned_at", "pk")
    )
    return [
        {
            "id": row.pk,
            "url": reverse("goals:unplan_reward", args=[goal.club.slug, goal.pk, row.pk]),
            "label": row.get_kind_display(),
            "name": (row.shop or row.quest or row.downtime_action or row.location).name,
        }
        for row in rows
    ]


def reward_name(row) -> str:
    target = row.shop or row.quest or row.downtime_action or row.location
    return f"{row.get_kind_display()}: {target.name}"


def _url(club, row):
    slug = club.slug
    if row.kind == Kind.SHOP:
        return (
            reverse("shops:detail", args=[slug, row.shop_id])
            if feature_enabled(club, "shops")
            else None
        )
    if row.kind == Kind.QUEST:
        return (
            reverse("quests:detail", args=[slug, row.quest_id])
            if feature_enabled(club, "quests")
            else None
        )
    if row.kind == Kind.DOWNTIME:
        return (
            reverse("downtime:action", args=[slug, row.downtime_action_id])
            if feature_enabled(club, "downtime")
            else None
        )
    if not feature_enabled(club, "map"):
        return None
    tile = row.location.tile
    return reverse("map:tile", args=[slug, tile.map_id, tile.q, tile.r])


def opened_rewards(goal) -> list[dict]:
    rows = (
        goal.rewards.filter(opened_at__isnull=False)
        .select_related("shop", "quest", "downtime_action", "location__tile")
        .order_by("opened_at", "pk")
    )
    out = []
    for row in rows:
        target = row.shop or row.quest or row.downtime_action or row.location
        out.append(
            {
                "label": row.get_kind_display(),
                "name": target.name,
                "opened_at": row.opened_at,
                "url": _url(goal.club, row),
            }
        )
    return out
