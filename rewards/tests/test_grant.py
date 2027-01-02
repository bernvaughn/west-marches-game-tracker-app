from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest

from accounts.features import set_feature
from accounts.models import Message
from downtime.models import DowntimePointEntry
from ledger.models import LedgerEntry
from ledger.services import Line, coin_balance
from play_sessions.models import SessionWrapup, WrapupXP
from player_items.models import PlayerNotice
from rewards import states
from rewards.grant import GrantError, GrantNotUndoable, grant_request, undo_grant, wrapup_hint
from rewards.models import RewardRequestLine

pytestmark = [pytest.mark.story("U705"), pytest.mark.django_db]


def give(reward_request, by, **over):
    args = {
        "lines": [Line(item=reward_request.lines.first().item, quantity=2)],
        "coins": 500,
        "xp": 300,
        "points": 0,
        "note": "Rewards",
        "date": date(2026, 1, 2),
    }
    args.update(over)
    return grant_request(reward_request, by=by, **args)


def test_grant_writes_everything(reward_request, game_master, character):
    grant = give(reward_request, game_master)
    entry = LedgerEntry.objects.get(kind="award")
    assert entry.source_message_id == reward_request.message_id
    assert list(grant.ledger_entries.all()) == [entry]
    assert coin_balance(character) == 500
    character.refresh_from_db()
    assert character.xp == 300
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == Message.Status.HANDLED
    reward_request.refresh_from_db()
    assert reward_request.decided_by == game_master
    assert reward_request.decided_at is not None


def test_points_use_grant_source(reward_request, game_master, club):
    set_feature(club, "downtime", True)
    grant = give(reward_request, game_master, points=2)
    entry = grant.point_entries.get()
    assert entry.delta == 2
    assert entry.source == f"reward_grant:{grant.pk}"


def test_points_refused_when_downtime_off(reward_request, game_master, club):
    set_feature(club, "downtime", False)
    with pytest.raises(GrantError):
        give(reward_request, game_master, points=2)


def test_text_line_makes_changed_notice(reward_request, game_master):
    give(reward_request, game_master)
    assert "with changes" in PlayerNotice.objects.get().text


def test_exact_ask_is_granted_notice(
    make_reward_request, character, played_session, item, game_master
):
    request = make_reward_request(character, played_session, ask_loot=True, ask_xp=True, coins=100)
    RewardRequestLine.objects.create(request=request, item=item, quantity=1)
    give(request, game_master, lines=[Line(item=item, quantity=1)], coins=100, xp=50)
    assert "with changes" not in PlayerNotice.objects.get().text


def test_refuses_handled_and_empty(reward_request, game_master):
    with pytest.raises(GrantError):
        give(reward_request, game_master, lines=[], coins=0, xp=0)
    give(reward_request, game_master)
    with pytest.raises(GrantError):
        give(reward_request, game_master)


def test_state_after_grant_and_undo(reward_request, game_master, character, played_session):
    pair = (character.pk, played_session.pk)

    def loot_state():
        return states.states_for(character.club, [pair])[pair].loot.state

    assert loot_state() == states.REQUESTED
    grant = give(reward_request, game_master)
    assert loot_state() == states.AWARDED
    undo_grant(grant, game_master)
    assert loot_state() == states.REQUESTED


def test_undo_reverses(reward_request, game_master, character, club):
    set_feature(club, "downtime", True)
    grant = give(reward_request, game_master, points=3)
    undo_grant(grant, game_master)
    grant.refresh_from_db()
    assert grant.undone_at is not None and grant.undone_by == game_master
    assert coin_balance(character) == 0
    character.refresh_from_db()
    assert character.xp == 0
    assert sum(e.delta for e in DowntimePointEntry.objects.filter(character=character)) == 0
    assert LedgerEntry.objects.filter(kind="reversal").count() == 1
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == Message.Status.OPEN
    with pytest.raises(GrantNotUndoable):
        undo_grant(grant, game_master)
    give(reward_request, game_master)


def test_undo_refuses_when_xp_short(reward_request, game_master, character):
    grant = give(reward_request, game_master)
    type(character).objects.filter(pk=character.pk).update(xp=10)
    with pytest.raises(GrantNotUndoable):
        undo_grant(grant, game_master)


def test_wrapup_hint(reward_request, game_master, character, played_session):
    reward_request.xp = None
    wrapup = SessionWrapup.objects.create(session=played_session, created_by=game_master)
    WrapupXP.objects.create(wrapup=wrapup, character=character, amount=300)
    assert "300 XP" in wrapup_hint(reward_request)["xp"]
    reward_request.ask_xp = False
    assert wrapup_hint(reward_request)["xp"] == ""


@pytest.mark.story("U2430")
def test_undo_and_regrant_notice_count(reward_request, game_master):
    granted = PlayerNotice.objects.filter(
        character=reward_request.character, text__contains="was granted"
    )
    grant = give(reward_request, game_master)
    assert granted.count() == 1
    undo_grant(grant, game_master)
    assert granted.count() == 0
    give(reward_request, game_master)
    assert granted.count() == 1


@pytest.mark.story("U2506")
def test_undo_uses_club_date(reward_request, game_master, club):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    grant = give(reward_request, game_master)
    evening = datetime(2027, 1, 2, 1, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=evening):
        undo_grant(grant, game_master)
    assert LedgerEntry.objects.get(kind="reversal").date == date(2027, 1, 1)
