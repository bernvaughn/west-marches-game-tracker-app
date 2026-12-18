"""Club numbers for the invite poster (story U587)."""

from collections.abc import Callable
from dataclasses import dataclass

from django.db.models import Max
from django.utils import timezone

from accounts.models import ClubPosterSettings, Membership
from play_sessions.models import PlaySession
from player_characters.models import Character
from player_items.models import PlayerItem
from quests.models import QuestCompletion
from shops.models import Shop


@dataclass(frozen=True)
class PosterStat:
    key: str
    label: str
    count: Callable
    default: bool


def _top_level(club):
    best = Character.objects.for_club(club).living().not_archived().aggregate(m=Max("level"))["m"]
    return best or 0


STATS = [
    PosterStat(
        "players", "Players", lambda c: Membership.objects.for_club(c).current().count(), True
    ),
    PosterStat(
        "characters",
        "Characters",
        lambda c: Character.objects.for_club(c).living().not_archived().count(),
        True,
    ),
    PosterStat(
        "dead_characters",
        "Fallen characters",
        lambda c: Character.objects.for_club(c).dead().count(),
        True,
    ),
    PosterStat("items", "Items found", lambda c: PlayerItem.objects.for_club(c).count(), True),
    PosterStat(
        "sessions",
        "Sessions played",
        lambda c: (
            PlaySession.objects.for_club(c)
            .filter(cancelled=False, starts_at__lt=timezone.now())
            .count()
        ),
        False,
    ),
    PosterStat(
        "quests", "Quests completed", lambda c: QuestCompletion.objects.for_club(c).count(), False
    ),
    PosterStat("shops", "Shops in town", lambda c: Shop.objects.for_club(c).count(), False),
    PosterStat("top_level", "Highest level", _top_level, False),
]
STAT_KEYS = [s.key for s in STATS]
DEFAULT_KEYS = [s.key for s in STATS if s.default]


def _ordered(keys):
    wanted = set(keys)
    return [k for k in STAT_KEYS if k in wanted]


def chosen_keys(club):
    row = ClubPosterSettings.objects.for_club(club).first()
    if row is None:
        return list(DEFAULT_KEYS)
    return _ordered(row.stats)


def save_keys(club, keys):
    kept = _ordered(keys)
    ClubPosterSettings.objects.update_or_create(club=club, defaults={"stats": kept})
    return kept


def poster_numbers(club, keys):
    wanted = set(keys)
    return [(s.label, s.count(club)) for s in STATS if s.key in wanted]
