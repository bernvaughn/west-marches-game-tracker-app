from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from ledger.models import LedgerEntry
from play_sessions.hooks_wrapup import wrapup_status
from play_sessions.models import PlaySession, SessionAttendance, SessionWrapup
from rewards.models import RewardMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U704")]


@pytest.fixture
def tracked():
    with override_settings(SESSION_REWARDS_START=timezone.now() - timedelta(days=30)):
        yield


def _rows(club, session):
    return {r["key"]: r for r in wrapup_status(club, session)["rows"]}


def test_tracked_all_open(tracked, club, played_session):
    status = wrapup_status(club, played_session)
    keys = [r["key"] for r in status["rows"]]
    assert keys.index("xp") == keys.index("loot") + 1
    rows = _rows(club, played_session)
    assert not rows["loot"]["done"]
    assert not rows["xp"]["done"]
    assert not rows["points"]["done"]


def test_tracked_request_and_mark_make_done(
    tracked, club, character, played_session, make_reward_request
):
    make_reward_request(character, played_session, ask_loot=True, ask_xp=True)
    rows = _rows(club, played_session)
    assert rows["loot"]["done"] and rows["xp"]["done"]
    assert not rows["points"]["done"]
    RewardMark.objects.create(
        character=character, session=played_session, reward=RewardMark.Reward.POINTS
    )
    assert _rows(club, played_session)["points"]["done"]


def test_tracked_one_open_keeps_not_done(
    tracked, club, character, played_session, make_reward_request, player
):
    from player_characters.models import Character

    other = Character.objects.create(club=club, owner=character.owner, name="Bo")
    SessionAttendance.objects.create(session=played_session, character=other, played=True)
    make_reward_request(character, played_session, ask_loot=True)
    assert not _rows(club, played_session)["loot"]["done"]
    RewardMark.objects.create(
        character=other, session=played_session, reward=RewardMark.Reward.LOOT
    )
    assert _rows(club, played_session)["loot"]["done"]


def test_tracked_no_played_character(tracked, club):
    session = PlaySession.objects.create(
        club=club, title="Empty", starts_at=timezone.now() - timedelta(days=1)
    )
    rows = _rows(club, session)
    assert not rows["loot"]["done"] and not rows["xp"]["done"] and not rows["points"]["done"]


def test_tracked_wrapup_giving_nothing(tracked, club, played_session, game_master):
    SessionWrapup.objects.create(session=played_session, created_by=game_master)
    rows = _rows(club, played_session)
    assert not rows["loot"]["done"]
    assert rows["attendance"]["done"] and rows["recap"]["done"]


def test_untracked_keeps_old_rule(club, character, played_session, game_master):
    with override_settings(SESSION_REWARDS_START=timezone.now() + timedelta(days=30)):
        assert "xp" not in _rows(club, played_session)
        assert not _rows(club, played_session)["loot"]["done"]
        LedgerEntry.objects.create(
            club=club,
            character=character,
            kind=LedgerEntry.Kind.AWARD,
            date=played_session.starts_at.date(),
            created_by=game_master,
        )
        assert _rows(club, played_session)["loot"]["done"]
