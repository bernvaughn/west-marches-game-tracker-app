"""Tests for average wealth by level on the economy page (U603)."""

from datetime import date, datetime, time, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.economy import snapshot_dates, wealth_by_level
from ledger.services import Line, record
from player_characters.models import Character, CharacterLevelChange

pytestmark = [pytest.mark.story("U603"), pytest.mark.django_db]

D = date(2026, 6, 10)
LONG_AGO = datetime(2020, 1, 1, tzinfo=timezone.get_current_timezone())


def at(d, hour=12):
    return timezone.make_aware(datetime.combine(d, time(hour)))


def make(club, user, name, level=3, **extra):
    owner = Membership.objects.get(user=user, club=club)
    c = Character.objects.create(club=club, owner=owner, name=name, level=level)
    Character.objects.filter(pk=c.pk).update(created=extra.pop("created", LONG_AGO), **extra)
    c.refresh_from_db()
    return c


@pytest.fixture
def pair(club, player, other_player):
    return make(club, player, "A"), make(club, other_player, "B")


def cell(club, d=D, level=3):
    table = wealth_by_level(club, [d])
    for row in table.rows:
        if row.level == level:
            return row.cells[0]
    return None


@pytest.mark.parametrize(
    "weeks, offsets",
    [
        (4, [0, 1, 2, 3]),
        (12, [0, 2, 4, 7, 9, 11]),
        (26, [0, 5, 10, 15, 20, 25]),
        (52, [0, 10, 20, 31, 41, 51]),
    ],
)
def test_snapshot_dates(weeks, offsets):
    today = date(2026, 12, 16)
    monday = date(2026, 12, 14)
    dates = snapshot_dates(weeks, today)
    expected = [monday - timedelta(days=7 * o) + timedelta(days=6) for o in offsets]
    expected[0] = today
    assert dates == sorted(expected)
    assert dates[-1] == today


def test_level_from_history(club, pair):
    a, b = pair
    for c in pair:
        CharacterLevelChange.objects.create(
            character=c, kind="level_up", total_before=2, total_after=3, at=at(D - timedelta(10))
        )
        Character.objects.filter(pk=c.pk).update(level=5)
    assert cell(club, D).count == 2  # level 3 after the change
    assert cell(club, D - timedelta(20), level=2).count == 2  # before the first change
    assert cell(club, D - timedelta(20), level=3) is None
    assert cell(club, D, level=5) is None


def test_no_change_uses_current_level(club, pair):
    assert cell(club, D, level=3).count == 2


def test_coins_and_items_at_todays_value(club, pair):
    a, b = pair
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    record(a, "award", [Line(coins=1000)], date=D)
    record(a, "award", [Line(item=rope, quantity=2)], date=D)
    record(b, "award", [Line(coins=5000)], date=D + timedelta(days=1))
    Item.objects.filter(pk=rope.pk).update(value_cp=300)
    # A: 1000 + 2*300 = 1600; B: 0 (line after the date)
    assert cell(club, D).avg_cp == 800
    assert cell(club, D + timedelta(days=1)).avg_cp == (1600 + 5000) // 2


def test_stacked_item_value(club, pair):
    a, _ = pair
    arrows = Item.objects.create(club=club, name="Arrows", value_cp=100, value_units=20)
    record(a, "award", [Line(item=arrows, quantity=40)], date=D)
    assert cell(club, D).avg_cp == 200 // 2


def test_created_later_not_counted(club, pair):
    a, b = pair
    Character.objects.filter(pk=b.pk).update(created=at(D + timedelta(days=1)))
    assert cell(club, D) is None
    assert cell(club, D + timedelta(days=1)).count == 2


def test_dead_counts_up_to_death(club, pair):
    a, b = pair
    Character.objects.filter(pk=b.pk).update(died_on=D)
    assert cell(club, D).count == 2
    assert cell(club, D + timedelta(days=1)) is None


def test_archived_counts_until_archived(club, pair):
    a, b = pair
    Character.objects.filter(pk=b.pk).update(archived_at=at(D))
    assert cell(club, D).count == 2
    assert cell(club, D + timedelta(days=1)) is None


def test_single_character_level_has_no_row(club, pair, player):
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="Solo", level=9)
    table = wealth_by_level(club, [D])
    assert [r.level for r in table.rows] == [3]


def test_other_club_never_counts(club, other_club, pair):
    a, _ = pair
    record(a, "award", [Line(coins=1000)], date=D)
    assert wealth_by_level(other_club, [D]).rows == []
    assert cell(club, D).avg_cp == 500


def test_query_count_bounded(club, pair, player):
    dates = [D + timedelta(days=7 * i) for i in range(6)]
    a, b = pair

    def count():
        with CaptureQueriesContext(connection) as ctx:
            wealth_by_level(club, dates)
        return len(ctx)

    for i in range(3):
        rope = Item.objects.create(club=club, name=f"Rope{i}", value_cp=100)
        record(a, "award", [Line(item=rope, quantity=1)], date=D)
    small = count()
    owner = Membership.objects.get(user=player, club=club)
    for i in range(4):
        c = Character.objects.create(club=club, owner=owner, name=f"X{i}", level=3)
        thing = Item.objects.create(club=club, name=f"Gem{i}", value_cp=10)
        record(c, "award", [Line(item=thing, quantity=1), Line(coins=5)], date=D)
    assert small <= 9
    assert count() == small


def test_view_shows_section(login, club, club_admin, pair):
    html = login(club_admin).get(reverse("economy:index", args=[club.slug])).content.decode()
    assert "Average wealth by level" in html
    assert "Level 3" in html
    assert "2 characters" in html
