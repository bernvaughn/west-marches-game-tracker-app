"""Tests for the economy page (U602)."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from downtime.models import DowntimeAction, DowntimeResult
from ledger.economy import SourceRow, Week, advice, economy_advice, weekly_flows
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.models import Character

pytestmark = [pytest.mark.story("U602"), pytest.mark.django_db]

TODAY = date(2026, 12, 16)  # a Wednesday
MONDAY = date(2026, 12, 14)


def url(club):
    return reverse("economy:index", args=[club.slug])


def by_key(week):
    return {s.key: s for s in week.sources}


@pytest.mark.parametrize("who", ["club_admin", "game_master"])
def test_gm_and_admin_see_page(request, login, club, who):
    r = login(request.getfixturevalue(who)).get(url(club))
    assert r.status_code == 200
    assert "Economy" in r.content.decode()


def test_player_forbidden(login, club, player):
    assert login(player).get(url(club)).status_code == 403


def test_bad_weeks_falls_back(login, club, club_admin):
    c = login(club_admin)
    assert c.get(url(club), {"weeks": "x"}).context["weeks"] == 12
    assert c.get(url(club), {"weeks": "7"}).context["weeks"] == 12
    assert c.get(url(club), {"weeks": "26"}).context["weeks"] == 26


def test_menu_entry(login, club, club_admin, player):
    assert (
        url(club)
        in login(club_admin).get(reverse("ledger:index", args=[club.slug])).content.decode()
    )
    assert (
        url(club)
        not in login(player).get(reverse("ledger:index", args=[club.slug])).content.decode()
    )


@pytest.mark.parametrize(
    "kind, coins, source, side",
    [
        ("award", 100, "awards", "in"),
        ("quest_reward", 100, "quests", "in"),
        ("quest_turn_in", 100, "quests", "in"),
        ("purchase", -100, "purchases", "out"),
        ("sale", 100, "sales", "in"),
        ("player_shop", 100, "player_shop", "in"),
        ("opened", 100, "opened", "in"),
        ("enchanted", -100, "enchanting", "out"),
        ("disenchanted", 100, "enchanting", "in"),
        ("goal_gift", 100, "goals", "in"),
        ("adjustment", 100, "corrections", "in"),
        ("consumed", -100, "corrections", "out"),
    ],
)
def test_kind_maps_to_source(club, character, kind, coins, source, side):
    if coins < 0:
        record(character, "award", [Line(coins=500)], date=MONDAY - timedelta(days=30))
    record(character, kind, [Line(coins=coins)], date=MONDAY)
    week = weekly_flows(club, 4, today=TODAY).weeks[0]
    row = by_key(week)[source]
    assert (row.coins_in if side == "in" else row.coins_out) == 100


def test_downtime_award(club, character):
    entry = record(character, "award", [Line(coins=100)], date=MONDAY)
    action = DowntimeAction.objects.create(club=club, name="Work", cost=1)
    DowntimeResult.objects.create(character=character, action=action, ledger_entry=entry)
    rows = by_key(weekly_flows(club, 4, today=TODAY).weeks[0])
    assert rows["downtime"].coins_in == 100
    assert "awards" not in rows


def test_reversal_nets_out(club, character):
    entry = record(character, "award", [Line(coins=100)], date=MONDAY)
    record(character, "reversal", [Line(coins=-100)], date=MONDAY, reverses=entry)
    flows = weekly_flows(club, 4, today=TODAY)
    row = by_key(flows.weeks[0])["awards"]
    assert (row.coins_in, row.coins_out, row.net) == (100, 100, 0)
    assert flows.net == 0


def test_reversal_of_downtime_counts_in_downtime(club, character):
    entry = record(character, "award", [Line(coins=100)], date=MONDAY)
    action = DowntimeAction.objects.create(club=club, name="Work", cost=1)
    DowntimeResult.objects.create(character=character, action=action, ledger_entry=entry)
    record(character, "reversal", [Line(coins=-100)], date=MONDAY, reverses=entry)
    rows = by_key(weekly_flows(club, 4, today=TODAY).weeks[0])
    assert rows["downtime"].net == 0
    assert rows["downtime"].coins_out == 100
    assert "corrections" not in rows


def test_other_club_never_counts(club, other_club, character, other_player):
    owner = other_player.memberships.create(club=other_club)
    foreign = Character.objects.create(club=other_club, owner=owner, name="Zed")
    record(foreign, "award", [Line(coins=999)], date=MONDAY)
    record(character, "award", [Line(coins=5)], date=MONDAY)
    assert weekly_flows(club, 4, today=TODAY).coins_in == 5


def test_empty_weeks_and_monday_start(club, character):
    record(character, "award", [Line(coins=10)], date=MONDAY + timedelta(days=6))
    record(character, "award", [Line(coins=20)], date=MONDAY - timedelta(days=1))
    flows = weekly_flows(club, 4, today=TODAY)
    assert len(flows.weeks) == 4
    assert [w.start for w in flows.weeks] == [MONDAY - timedelta(days=7 * i) for i in range(4)]
    assert all(w.start.weekday() == 0 for w in flows.weeks)
    assert flows.weeks[0].coins_in == 10
    assert flows.weeks[1].coins_in == 20
    assert flows.weeks[2].coins_in == 0
    assert flows.weeks[3].sources == []


def test_page_shows_zero_weeks(login, club, club_admin):
    r = login(club_admin).get(url(club))
    text = r.content.decode()
    assert "No coins moved." in text
    assert "0 cp" in text


def test_query_count_fixed(club, character):
    record(character, "award", [Line(coins=10_000)], date=MONDAY)
    for i in range(30):
        record(character, "purchase", [Line(coins=-1)], date=MONDAY - timedelta(days=7 * i))
    LedgerEntry.objects.count()

    def count(weeks):
        with CaptureQueriesContext(connection) as ctx:
            weekly_flows(club, weeks, today=TODAY)
        return len(ctx)

    assert count(4) == count(52) == 1


# --- Sessions source and advice (U1280-U1283) ---


def _wrapup(club, game_master):
    from play_sessions.models import PlaySession, SessionWrapup

    session = PlaySession.objects.create(club=club, title="Game", starts_at=timezone.now())
    return session, SessionWrapup.objects.create(session=session, created_by=game_master)


def _grant(club, character, game_master, session):
    from accounts.models import Message
    from rewards.models import RewardGrant, RewardRequest

    membership = club.memberships.first()
    req = RewardRequest.objects.create(
        club=club,
        character=character,
        session=session,
        message=Message.objects.create(club=club, sender=membership, body="Hi"),
    )
    return RewardGrant.objects.create(
        request=req, character=character, session=session, created_by=game_master
    )


@pytest.mark.story("U1280")
def test_wrapup_award_is_sessions(club, character, game_master):
    _, wrapup = _wrapup(club, game_master)
    entry = record(character, "award", [Line(coins=100)], date=MONDAY)
    wrapup.ledger_entries.add(entry)
    rows = by_key(weekly_flows(club, 4, today=TODAY).weeks[0])
    assert rows["sessions"].coins_in == 100
    assert "awards" not in rows


@pytest.mark.story("U1280")
def test_grant_with_session_is_sessions_without_is_awards(club, character, game_master):
    session, _ = _wrapup(club, game_master)
    with_session = _grant(club, character, game_master, session)
    with_session.ledger_entries.add(record(character, "award", [Line(coins=100)], date=MONDAY))
    plain = _grant(club, character, game_master, session)
    plain.session = None
    plain.save()
    plain.ledger_entries.add(record(character, "award", [Line(coins=7)], date=MONDAY))
    rows = by_key(weekly_flows(club, 4, today=TODAY).weeks[0])
    assert rows["sessions"].coins_in == 100
    assert rows["awards"].coins_in == 7


@pytest.mark.story("U1280")
def test_reversal_of_session_award_nets_out(club, character, game_master):
    _, wrapup = _wrapup(club, game_master)
    entry = record(character, "award", [Line(coins=100)], date=MONDAY)
    wrapup.ledger_entries.add(entry)
    record(character, "reversal", [Line(coins=-100)], date=MONDAY, reverses=entry)
    rows = by_key(weekly_flows(club, 4, today=TODAY).weeks[0])
    assert rows["sessions"].net == 0
    assert "corrections" not in rows


def _week(**flows):
    rows = [SourceRow(k, k, *v) for k, v in flows.items()]
    return Week(start=MONDAY, end=MONDAY, sources=rows)


def _four(**flows):
    return [_week(**flows), _week(**flows), Week(MONDAY, MONDAY), Week(MONDAY, MONDAY)]


def keys(lines):
    return [line.key for line in lines]


@pytest.mark.story("U1281")
def test_downtime_line_values():
    weeks = [
        _week(downtime=(4000, 0), sessions=(500, 0), purchases=(0, 5000)),
        _week(downtime=(4000, 0), sessions=(500, 0)),
    ]
    (line,) = advice(weeks, 1)
    assert (line.key, line.downtime_gp, line.session_gp) == ("downtime", 80, 10)


@pytest.mark.story("U1281")
def test_downtime_exactly_twice_no_line_and_zero_sessions_line():
    twice = [_week(downtime=(2000, 0), sessions=(1000, 0), purchases=(0, 5000))] * 2
    assert advice(twice, 1) == []
    none = [_week(downtime=(100, 0), purchases=(0, 100))] * 2
    assert keys(advice(none, 1)) == ["downtime"]


@pytest.mark.story("U1281")
def test_players_split_totals():
    weeks = [_week(downtime=(8000, 0), purchases=(0, 8000))] * 2
    assert advice(weeks, 2)[0].downtime_gp == 80


@pytest.mark.story("U1282")
def test_spending_line():
    weeks = [_week(awards=(5000, 0), purchases=(0, 100))] * 2
    (line,) = advice(weeks, 1)
    assert (line.key, line.percent) == ("spending", 2)


@pytest.mark.story("U1282")
def test_spending_exactly_quarter_or_no_earnings_no_line():
    quarter = [_week(awards=(400, 0), purchases=(0, 100))] * 2
    assert advice(quarter, 1) == []
    nothing = [_week(purchases=(0, 100)), _week(corrections=(100, 0))]
    assert advice(nothing, 1) == []


@pytest.mark.story("U1283")
def test_one_week_of_data_no_advice():
    weeks = [_week(downtime=(9000, 0)), Week(MONDAY, MONDAY)]
    assert advice(weeks, 1) == []
    assert advice([_week(downtime=(9000, 0))] * 2, 0) == []


@pytest.mark.story("U1283")
def test_current_week_never_counts(club, character):
    record(character, "award", [Line(coins=9000)], date=MONDAY)
    record(character, "award", [Line(coins=9000)], date=MONDAY + timedelta(days=1))
    assert economy_advice(club, today=TODAY) == []


@pytest.mark.story("U1281", "U1282")
def test_economy_advice_counts_characters(club, character, game_master):
    other = Character.objects.create(
        club=club, owner=club.memberships.get(user=game_master), name="Bo", level=1
    )
    for weeks_ago in (1, 2):
        d = MONDAY - timedelta(days=7 * weeks_ago)
        for c in (character, other):
            e = record(c, "award", [Line(coins=4000)], date=d)
            action = DowntimeAction.objects.create(club=club, name=f"W{c.pk}{weeks_ago}", cost=1)
            DowntimeResult.objects.create(character=c, action=action, ledger_entry=e)
    lines = economy_advice(club, today=TODAY)
    assert keys(lines) == ["downtime", "spending"]
    assert lines[0].downtime_gp == 80


@pytest.mark.story("U1281", "U1282")
def test_page_shows_lines_and_links(login, club, club_admin, character, monkeypatch):
    for weeks_ago in (1, 2):
        e = record(
            character, "award", [Line(coins=4000)], date=MONDAY - timedelta(days=7 * weeks_ago)
        )
        action = DowntimeAction.objects.create(club=club, name=f"W{weeks_ago}", cost=1)
        DowntimeResult.objects.create(character=character, action=action, ledger_entry=e)
    monkeypatch.setattr("ledger.views_economy.timezone", SimpleNamespace(localdate=lambda: TODAY))
    text = login(club_admin).get(url(club)).content.decode()
    assert "Downtime paid 80 gp per player" in text
    assert "Players spent 0% of what they earned" in text
    assert reverse("downtime:actions", args=[club.slug]) in text
    assert reverse("shops:manage_list", args=[club.slug]) in text


@pytest.mark.story("U1281", "U1282")
def test_page_without_data_shows_no_advice(login, club, club_admin):
    text = login(club_admin).get(url(club)).content.decode()
    assert "Downtime paid" not in text
    assert "Players spent" not in text


@pytest.mark.story("U2504")
@pytest.mark.parametrize(
    "zone, moment, monday",
    [
        ("America/New_York", datetime(2027, 1, 4, 1, tzinfo=UTC), date(2026, 12, 28)),
        ("Asia/Tokyo", datetime(2027, 1, 3, 23, tzinfo=UTC), date(2027, 1, 4)),
    ],
)
def test_week_boundary_in_club_zone(club, zone, moment, monday):
    club.timezone = zone
    with patch("django.utils.timezone.now", return_value=moment):
        assert weekly_flows(club, 1).weeks[0].start == monday
        with patch("ledger.economy.advice") as advice_mock:
            economy_advice(club)
            weeks, _ = advice_mock.call_args.args
            assert weeks[0].start == monday - timedelta(days=7)
