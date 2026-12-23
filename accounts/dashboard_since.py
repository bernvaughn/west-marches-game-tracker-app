"""The "Since you were last here" dashboard card (story U1010)."""

from collections import defaultdict

from django.db.models import Sum
from django.http import HttpRequest
from django.urls import reverse
from django.utils import timezone

from accounts.activity import last_visit_before_today
from accounts.dashboard_providers import BaseDashboardProvider
from accounts.features import feature_enabled
from core.request_memo import memo
from core.whats_new import collect, local_day

MIN_DAYS = 3
MAX_OPENED = 5
MAX_ITEMS = 3


def _seen(club, membership):
    """The last visit before today when it is MIN_DAYS or more days ago, else None. No query."""
    if membership is None:
        return None
    seen = last_visit_before_today(membership, club)
    if seen is None:
        return None
    today = local_day(club, timezone.now())
    if (today - local_day(club, seen)).days < MIN_DAYS:
        return None
    return seen


def _build(club, character, seen):
    from downtime.models import DowntimePointEntry
    from ledger.models import LedgerEntry, LedgerLine

    today = local_day(club, timezone.now())
    points = 0
    if feature_enabled(club, "downtime"):
        points = (
            DowntimePointEntry.objects.filter(
                character=character, delta__gt=0, created__gt=seen
            ).aggregate(total=Sum("delta"))["total"]
            or 0
        )

    kinds = [
        LedgerEntry.Kind.AWARD,
        LedgerEntry.Kind.QUEST_REWARD,
        LedgerEntry.Kind.GOAL_GIFT,
    ]
    rows = LedgerLine.objects.filter(
        entry__character=character, entry__kind__in=kinds, entry__created__gt=seen
    ).values_list("coins", "quantity", "item__name")
    coins = 0
    totals = defaultdict(int)
    for line_coins, quantity, name in rows:
        if line_coins > 0:
            coins += line_coins
        if name and quantity > 0:
            totals[name] += quantity
    items = sorted(totals.items(), key=lambda pair: pair[0].casefold())

    new = collect(club, seen, today)["new"]
    return {
        "club": club,
        "points": points,
        "points_url": reverse("downtime:play", kwargs={"club_slug": club.slug}),
        "coins": coins,
        "items": items[:MAX_ITEMS],
        "items_more": max(len(items) - MAX_ITEMS, 0),
        "history_url": reverse("ledger:character_history", args=[club.slug, character.pk]),
        "opened": new[:MAX_OPENED],
        "opened_more": max(len(new) - MAX_OPENED, 0),
        "town_url": reverse("shops:index", kwargs={"club_slug": club.slug}),
        "has_lines": bool(points or coins or items or new),
    }


class SinceDashboardProvider(BaseDashboardProvider):
    """What a player earned and what opened since their last visit, after 3 or more days away."""

    key = "since"
    order = 1
    template = "accounts/_dashboard_since.html"

    def _context(self, club, character, membership):
        if character is None:
            return None
        seen = _seen(club, membership)
        if seen is None:
            return None
        key = ("since_card", character.pk, membership.pk)
        return memo(key, lambda: _build(club, character, seen))

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        return self._context(club, character, membership) or {}

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        ctx = self._context(club, character, membership)
        return bool(ctx and ctx["has_lines"])
