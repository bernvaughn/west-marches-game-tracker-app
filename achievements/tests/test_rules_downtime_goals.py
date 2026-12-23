import pytest
from django.db import transaction

from achievements import services
from achievements.models import AchievementState
from downtime.models import DowntimeAction, DowntimeResult
from goals.models import ClubGoal, GoalGift
from ledger.models import LedgerEntry
from player_items.models import PlayerNotice

pytestmark = pytest.mark.story("U582")

K = LedgerEntry.Kind


def _keys(character):
    return set(character.achievements.values_list("key", flat=True))


def _jobs(club, character, count):
    action = DowntimeAction.objects.create(club=club, name="Work")
    for _ in range(count):
        DowntimeResult.objects.create(character=character, action=action)


def _goal(club):
    return ClubGoal.objects.create(club=club, name="Bridge")


def _gifts(club, character, count, goal=None, ledger=False):
    goal = goal or _goal(club)
    made = []
    for _ in range(count):
        entry = (
            LedgerEntry.objects.create(club=club, character=character, kind=K.AWARD)
            if ledger
            else None
        )
        made.append(GoalGift.objects.create(goal=goal, character=character, ledger_entry=entry))
    return made


def test_downtime_rules(club, character):
    _jobs(club, character, 1)
    services.sync(character)
    assert _keys(character) == {"downtime_1"}
    _jobs(club, character, 9)
    services.sync(character)
    assert _keys(character) == {"downtime_1", "downtime_10"}


def test_downtime_in_another_club_does_not_count(club, other_club, character):
    action = DowntimeAction.objects.create(club=other_club, name="Work")
    DowntimeResult.objects.create(character=character, action=action)
    services.sync(character)
    assert _keys(character) == set()


def test_goal_gift_rules(club, character):
    _gifts(club, character, 1)
    services.sync(character)
    assert _keys(character) == {"goals_1"}
    _gifts(club, character, 4)
    services.sync(character)
    assert _keys(character) == {"goals_1", "goals_5"}


def test_reversed_gift_does_not_count(club, character):
    gift = _gifts(club, character, 1, ledger=True)[0]
    LedgerEntry.objects.create(
        club=club, character=character, kind=K.REVERSAL, reverses=gift.ledger_entry
    )
    services.sync(character)
    assert _keys(character) == set()


def test_new_rules_backfill_silently(club, character):
    _jobs(club, character, 1)
    _gifts(club, character, 1)
    AchievementState.objects.filter(character=character).update(known_rules=[])
    PlayerNotice.objects.all().delete()
    services.sync(character)
    rows = character.achievements.filter(key__in=["downtime_1", "goals_1"])
    assert rows.count() == 2
    assert all(r.backfilled for r in rows)
    assert PlayerNotice.objects.count() == 0


def test_known_rules_send_a_notice(club, character):
    _jobs(club, character, 1)
    services.sync(character)
    assert PlayerNotice.objects.filter(text__contains="Odd jobs").count() == 1


def test_saving_a_result_triggers_sync(club, character, django_capture_on_commit_callbacks):
    PlayerNotice.objects.all().delete()
    transaction.get_connection().run_on_commit.clear()
    with django_capture_on_commit_callbacks(execute=True):
        _jobs(club, character, 1)
    assert "downtime_1" in _keys(character)


@pytest.mark.story("U989")
def test_downtime_rule_descriptions_say_action():
    from achievements.rules import _RULES

    texts = {r.key: r.description for r in _RULES.values()}
    assert texts["downtime_1"] == "Did 1 downtime action"
    assert texts["downtime_10"] == "Did 10 downtime actions"
