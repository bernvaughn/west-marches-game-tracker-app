"""The Characters list shows coins, points and last played, with search and sort (U656)."""

import re
from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from accounts.models import Membership
from downtime.models import DowntimePointEntry
from ledger.models import LedgerEntry, LedgerLine
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = pytest.mark.story("U656")


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _char(club, owner, name, level=1, coins=0, points=0, played_days_ago=None, **kw):
    c = Character.objects.create(club=club, owner=owner, name=name, level=level, **kw)
    if coins:
        entry = LedgerEntry.objects.create(club=club, character=c, kind="award")
        LedgerLine.objects.create(entry=entry, coins=coins)
    if points:
        DowntimePointEntry.objects.create(character=c, delta=points, kind="award")
    if played_days_ago is not None:
        s = PlaySession.objects.create(
            club=club, title="S", starts_at=timezone.now() - timedelta(days=played_days_ago)
        )
        SessionAttendance.objects.create(session=s, character=c, played=True)
    return c


def _get(login, user, club, **params):
    return login(user).get(reverse("characters:index", args=[club.slug]), params)


def _names(resp):
    return [c.name for c in resp.context["characters"]]


def test_columns_show_values(club, owner, game_master, login):
    _char(club, owner, "Rich", coins=1000, points=7, played_days_ago=3)
    _char(club, owner, "Poor")
    html = _get(login, game_master, club).content.decode()
    when = (timezone.now() - timedelta(days=3)).strftime("%-d %b %Y")
    assert when in html
    assert "Never" in html
    assert "Last played" in html and "Points" in html
    rows = {c.name: c for c in _get(login, game_master, club).context["characters"]}
    assert (rows["Rich"].coin_total, rows["Rich"].points_total) == (1000, 7)
    assert (rows["Poor"].coin_total, rows["Poor"].points_total) == (0, 0)
    assert rows["Poor"].last_played_at is None


def test_dead_character_shows_real_coins(club, owner, club_admin, login):
    _char(club, owner, "Fallen", coins=500, died_on=timezone.now().date())
    rows = _get(login, club_admin, club).context["characters"]
    assert rows[0].coin_total == 500


def test_points_hidden_when_downtime_off(club, owner, game_master, login):
    _char(club, owner, "A", points=3)
    set_feature(club, "downtime", False)
    club.save()
    resp = _get(login, game_master, club, sort="points")
    html = resp.content.decode()
    assert not re.search(r">\s*Points", html)
    assert "points_total" not in vars(resp.context["characters"][0])


def test_search_by_name_and_owner(club, owner, game_master, login):
    _char(club, owner, "Aldric")
    _char(club, owner, "Brenna")
    assert _names(_get(login, game_master, club, q="ald")) == ["Aldric"]
    owner_name = owner.user.display_name
    assert len(_names(_get(login, game_master, club, q=owner_name))) == 2
    resp = _get(login, game_master, club, q="zzz")
    assert "No characters match your search." in resp.content.decode()


@pytest.mark.parametrize(
    "key,order",
    [
        ("name", ["Ann", "Bob", "Cy"]),
        ("level", ["Ann", "Cy", "Bob"]),
        ("coins", ["Bob", "Ann", "Cy"]),
        ("points", ["Cy", "Bob", "Ann"]),
        ("last_played", ["Cy", "Ann", "Bob"]),
    ],
)
def test_each_sort_key_orders_both_ways(key, order, club, owner, game_master, login):
    _char(club, owner, "Ann", level=2, coins=50, points=5, played_days_ago=5)
    _char(club, owner, "Bob", level=9, coins=10, points=9)
    _char(club, owner, "Cy", level=4, coins=90, points=1, played_days_ago=1)
    # Bob has no session, so last played sorts him last in both directions.
    asc = _names(_get(login, game_master, club, sort=key, dir="asc"))
    desc = _names(_get(login, game_master, club, sort=key, dir="desc"))
    if key == "last_played":
        assert asc == ["Ann", "Cy", "Bob"]
        assert desc == ["Cy", "Ann", "Bob"]
    else:
        by = {"name": "name", "level": "level", "coins": "coin_total", "points": "points_total"}[
            key
        ]
        rows = {
            c.name: getattr(c, by, c.name)
            for c in _get(login, game_master, club).context["characters"]
        }
        assert asc == sorted(rows, key=lambda n: rows[n])
        assert desc == list(reversed(asc))


def test_default_order_puts_dead_last(club, owner, club_admin, login):
    _char(club, owner, "Aaa", died_on=timezone.now().date())
    _char(club, owner, "Zed")
    assert _names(_get(login, club_admin, club)) == ["Zed", "Aaa"]


def test_query_count_does_not_grow(club, owner, game_master, login):
    _char(club, owner, "C0", coins=5, points=1, played_days_ago=1)
    client = login(game_master)
    url = reverse("characters:index", args=[club.slug])
    client.get(url)
    with CaptureQueriesContext(connection) as base:
        client.get(url)
    for i in (1, 2):
        _char(club, owner, f"C{i}", coins=5, points=1, played_days_ago=i)
    with CaptureQueriesContext(connection) as more:
        client.get(url)
    assert len(more) == len(base)
