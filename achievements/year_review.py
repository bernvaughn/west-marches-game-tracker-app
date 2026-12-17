"""Data for a character's year in review. Pure functions, no request."""

from dataclasses import dataclass
from datetime import datetime

from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.features import feature_enabled
from achievements import services, sources
from achievements.rules import club_today
from ledger.models import LedgerEntry
from map.models import FoundMark, LocationCredit, TileVisit
from play_sessions.core import from_club_local, to_club_local
from play_sessions.last_session import played_sessions
from quests.models import QuestCompletion

FIND_KINDS = [LedgerEntry.Kind.AWARD, LedgerEntry.Kind.QUEST_REWARD, LedgerEntry.Kind.OPENED]


@dataclass(frozen=True)
class YearReview:
    year: int
    coins_earned: int | None
    coins_spent: int | None
    best_find: object
    show_private: bool
    tile_count: int | None
    place_names: list | None
    sessions: list | None
    quests: list | None
    achievements: list


def allowed_years(character):
    first = to_club_local(character.club, character.created).year
    last = club_today(character.club).year
    return list(range(first, max(first, last) + 1))


def year_bounds(club, year):
    return (
        from_club_local(club, datetime(year, 1, 1)),
        from_club_local(club, datetime(year + 1, 1, 1)),
    )


def _lines(character, year):
    from ledger.models import LedgerLine

    return sources.counted_lines(
        LedgerLine.objects.filter(
            entry__club=character.club, entry__character=character, entry__date__year=year
        )
    )


def coins(character, year):
    lines = _lines(character, year)
    earned = lines.filter(coins__gt=0).aggregate(t=Coalesce(Sum("coins"), 0))["t"]
    spent = lines.filter(coins__lt=0).aggregate(t=Coalesce(Sum("coins"), 0))["t"]
    return earned, -spent


def best_find(character, year):
    line = (
        _lines(character, year)
        .filter(entry__kind__in=FIND_KINDS, quantity__gt=0, item__isnull=False)
        .select_related("item")
        .order_by("-item__value_cp", "entry__date", "id")
        .first()
    )
    return line.item if line else None


def places(character, year):
    club = character.club
    tiles = TileVisit.objects.filter(character=character, map__club=club, date__year=year).count()
    names = {}
    for mark in FoundMark.objects.filter(
        character=character, location__tile__map__club=club, date__year=year
    ).select_related("location"):
        names[mark.location_id] = mark.location.name
    for credit in LocationCredit.objects.filter(
        characters=character, location__tile__map__club=club, date__year=year
    ).select_related("location"):
        names[credit.location_id] = credit.location.name
    return tiles, sorted(names.values(), key=str.lower)


def sessions(character, year):
    start, end = year_bounds(character.club, year)
    rows = played_sessions(character, timezone.now()).filter(
        session__starts_at__gte=start, session__starts_at__lt=end
    )
    return [
        (r.session.title, to_club_local(character.club, r.session.starts_at).date()) for r in rows
    ]


def quests(character, year):
    return list(
        QuestCompletion.objects.filter(
            character=character, quest__club=character.club, date__year=year
        )
        .select_related("quest")
        .order_by("date", "id")
    )


def achievements(character, year):
    return [a for a in services.achievements_for(character) if a.earned_on.year == year]


def build(character, year, *, show_private):
    club = character.club
    earned = spent = best = None
    if show_private:
        earned, spent = coins(character, year)
        best = best_find(character, year)
    tiles = names = played = done = None
    if feature_enabled(club, "map"):
        tiles, names = places(character, year)
        if not show_private:
            names = None
    if feature_enabled(club, "sessions"):
        played = sessions(character, year)
    if feature_enabled(club, "quests"):
        done = quests(character, year)
    return YearReview(
        year=year,
        coins_earned=earned,
        coins_spent=spent,
        best_find=best,
        show_private=show_private,
        tile_count=tiles,
        place_names=names,
        sessions=played,
        quests=done,
        achievements=achievements(character, year),
    )
