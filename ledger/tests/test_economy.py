"""Tests for the economy page (U602)."""

from datetime import date, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from downtime.models import DowntimeAction, DowntimeResult
from ledger.economy import weekly_flows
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
