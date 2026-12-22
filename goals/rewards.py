"""What a finished club goal opens: the waiting list, opening it, and what opened."""

from dataclasses import dataclass

from django.db import transaction
from django.urls import reverse

from accounts.features import feature_enabled
from downtime.models import DowntimeAction
from map.models import Location
from quests.models import Quest
from shops.models import Rotation, Shop
from shops.services import open_shops

from .models import ClubGoal, GoalReward

Kind = GoalReward.Kind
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
        return reverse("downtime:play", args=[slug]) if feature_enabled(club, "downtime") else None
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
