from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership
from downtime.models import DowntimePointEntry
from play_sessions import tables
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAward,
    SessionSettings,
    SessionTable,
)
from play_sessions.rsvp_awards import pay_due_rsvp_points
from play_sessions.wrapup import WrapupData, WrapupError, save_wrapup
from player_characters.models import Character
from rewards.grant import wrapup_hint
from rewards.wrapup import merge_into, open_requests

pytestmark = [pytest.mark.django_db, pytest.mark.story("U993")]


@pytest.fixture
def setup(club, player, other_player, game_master):
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )
    mine = Membership.objects.get(user=player, club=club)
    theirs = Membership.objects.get(user=other_player, club=club)
    a = Character.objects.create(club=club, owner=mine, name="Aria")
    c = Character.objects.create(club=club, owner=theirs, name="Cora")
    for member in (mine, theirs):
        PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    default = tables.default_table(session)
    table_b = SessionTable.objects.create(session=session, gm=game_master)
    return session, a, c, default, table_b


def _wrap(session, by, table, char, **extra):
    return save_wrapup(session, by, WrapupData(played={char: True}, **extra), table=table)


def test_attendance_points_paid_once_per_character(setup, club, game_master):
    session, a, c, default, table_b = setup
    SessionSettings.objects.update_or_create(club=club, defaults={"award_points": 2})
    _wrap(session, game_master, default, a)
    _wrap(session, game_master, table_b, c)
    assert SessionAward.objects.filter(session=session, character=a).get().points == 2
    assert SessionAward.objects.filter(session=session, character=c).get().points == 2
    assert SessionAward.objects.filter(session=session).count() == 2
    paid = DowntimePointEntry.objects.filter(source=f"play_session:{session.pk}")
    assert paid.filter(character=a).count() == 1
    assert paid.filter(character=c).count() == 1


def test_rsvp_points_not_paid_again_by_second_table(setup, club, game_master):
    session, a, c, default, table_b = setup
    SessionSettings.objects.update_or_create(club=club, defaults={"rsvp_points": 1})
    pay_due_rsvp_points(club)
    _wrap(session, game_master, default, a)
    count = DowntimePointEntry.objects.count()
    _wrap(session, game_master, table_b, c)
    pay_due_rsvp_points(club)
    assert DowntimePointEntry.objects.count() == count


def test_wrapup_hint_uses_the_requesters_table(setup, game_master, make_reward_request):
    session, a, c, default, table_b = setup
    _wrap(session, game_master, default, a, xp={a: 100})
    _wrap(session, game_master, table_b, c, xp={c: 40})
    request = make_reward_request(c, session, ask_xp=True)
    assert "40 XP" in wrapup_hint(request)["xp"]
    assert "100" not in wrapup_hint(request)["xp"]


def test_open_requests_and_merge_scope_to_table(setup, game_master, make_reward_request):
    session, a, c, default, table_b = setup
    _wrap(session, game_master, default, a)
    _wrap(session, game_master, table_b, c)
    req_a = make_reward_request(a, session, coins=10)
    req_c = make_reward_request(c, session, coins=10)
    assert [r.pk for r in open_requests(session, table=default)] == [req_a.pk]
    assert {r.pk for r in open_requests(session)} == {req_a.pk, req_c.pk}
    with pytest.raises(WrapupError, match="at this table"):
        merge_into(WrapupData(), [req_c.pk], session, table=default)
    data = WrapupData()
    merge_into(data, [req_a.pk], session, table=default)
    assert list(data.loot) == [a]
