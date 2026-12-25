"""Starter content for a new club, with a row per piece to track its state."""

from django.db import transaction

from downtime import starter as downtime_starter
from downtime.models import DowntimeAction
from goals import starter as goals_starter
from map import starter as map_starter
from map.models import HexMap
from play_sessions import starter as play_sessions_starter
from quests import starter as quests_starter
from quests.models import Quest

from . import plan_limits
from .models import StarterPiece


def _has_adventure(club):
    return DowntimeAction.objects.filter(club=club, prompts__is_root=True).exists()


def _has_quest(club):
    return Quest.objects.filter(club=club).exists()


def _has_map(club):
    return HexMap.objects.filter(club=club).exists()


def _seed_downtime(club):
    action = downtime_starter.seed_odd_jobs(club)
    downtime_starter.seed_night_watch(club)
    downtime_starter.seed_salt_wagons(club)
    return action


def _seed_adventure(club):
    return downtime_starter.seed_bricked_up_door(club)


def _seed_quest(club):
    return quests_starter.seed_torches_quest(club)


def _seed_map(club):
    return map_starter.seed_starter_map(club)


def _seed_rumour(club):
    return play_sessions_starter.seed_starter_rumour(club)


def _seed_goal(club):
    return goals_starter.seed_notice_board_goal(club)


# (key, plan feature or None, seed function, has_content function)
PIECES = (
    ("downtime", None, _seed_downtime, None),
    ("adventure", "adventures", _seed_adventure, _has_adventure),
    ("quest", "quests", _seed_quest, _has_quest),
    ("map", "map", _seed_map, _has_map),
    ("rumour", None, _seed_rumour, None),
    ("goal", None, _seed_goal, None),
)


def seed_starter_content(club):
    """Seed the pieces the plan allows now. Write a pending row for the rest."""
    if StarterPiece.objects.filter(club=club).exists():
        return {}
    results = {}
    for key, feature, seed, _has_content in PIECES:
        if feature is None or plan_limits.plan_allows(club, feature):
            results[key] = seed(club)
            status = "seeded"
        else:
            results[key] = None
            status = "pending"
        StarterPiece.objects.create(club=club, key=key, status=status)
    return results


def seed_pending_starters(club):
    """Seed pending pieces whose feature the plan now allows. Return the seeded keys."""
    by_key = {piece[0]: piece for piece in PIECES}
    seeded = []
    with transaction.atomic():
        rows = list(StarterPiece.objects.select_for_update().filter(club=club, status="pending"))
        for row in rows:
            _key, feature, seed, has_content = by_key[row.key]
            if feature is not None and not plan_limits.plan_allows(club, feature):
                continue
            if has_content is not None and has_content(club):
                row.status = "skipped"
            else:
                seed(club)
                row.status = "seeded"
                seeded.append(row.key)
            row.save(update_fields=["status", "changed_at"])
    return seeded
