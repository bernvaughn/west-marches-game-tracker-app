from datetime import date, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from shops.models import Rotation, Shop
from shops.services import (
    closing_soon_on,
    leave_dates,
    leave_notice,
    leaves_street_on,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("ClosingSoon")]


def street_url(club):
    return reverse("shops:index", args=[club.slug])


def detail_url(club, shop):
    return reverse("shops:detail", args=[club.slug, shop.pk])


def make_rotation(club, shop, open_date, close_date=None, name="R"):
    r = Rotation.objects.create(club=club, name=name, open_date=open_date, close_date=close_date)
    r.shops.add(shop)
    return r


def open_shop(club, name, open_date, close_date=None, **kw):
    shop = Shop.objects.create(club=club, name=name, **kw)
    make_rotation(club, shop, open_date, close_date)
    return shop


# --- Unit tests for service functions ---


def test_leave_notice_none_when_no_leave_date():
    assert leave_notice(None, date(2030, 12, 10)) is None


def test_leave_notice_none_when_leave_date_in_past():
    today = date(2030, 12, 10)
    assert leave_notice(today - timedelta(days=1), today) is None


@pytest.mark.parametrize(
    "days_ahead,label",
    [
        (0, "Last day"),
        (1, "2 days left"),
        (2, "3 days left"),
        (3, "4 days left"),
    ],
)
def test_leave_notice_closing_window_labels(days_ahead, label):
    today = date(2030, 12, 10)
    leaves = today + timedelta(days=days_ahead)
    notice = leave_notice(leaves, today)
    assert notice.label == label
    assert notice.date == leaves
    assert notice.date_text == f"{leaves.day} {leaves:%b}"
    assert notice.days_left == days_ahead + 1
    assert notice.closing_soon is True


def test_leave_notice_outside_window_shows_open_until():
    today = date(2030, 12, 10)
    notice = leave_notice(today + timedelta(days=4), today)
    assert notice.label == "Open until 14 Dec"
    assert notice.date_text == "14 Dec"
    assert notice.days_left == 5
    assert notice.closing_soon is False


def test_leave_notice_year_only_when_not_current_year():
    today = date(2030, 12, 10)
    assert leave_notice(date(2030, 12, 18), today).date_text == "18 Dec"
    assert leave_notice(date(2031, 1, 5), today).date_text == "5 Jan 2031"


def test_leaves_street_on_no_rotation(club):
    shop = Shop.objects.create(club=club, name="Empty")
    today = timezone.localdate()
    assert leaves_street_on(shop, today) is None


def test_leaves_street_on_single_dated_rotation(club):
    today = timezone.localdate()
    shop = open_shop(club, "Dated", today, today + timedelta(days=10))
    assert leaves_street_on(shop, today) == today + timedelta(days=10)


def test_leaves_street_on_undated_rotation(club):
    today = timezone.localdate()
    shop = open_shop(club, "Undated", today, close_date=None)
    assert leaves_street_on(shop, today) is None


def test_leaves_street_on_two_dated_rotations_uses_latest(club):
    today = timezone.localdate()
    shop = Shop.objects.create(club=club, name="TwoDated")
    make_rotation(club, shop, today, today + timedelta(days=2), "R1")
    make_rotation(club, shop, today, today + timedelta(days=20), "R2")
    assert leaves_street_on(shop, today) == today + timedelta(days=20)


def test_leaves_street_on_mixed_rotations_none(club):
    today = timezone.localdate()
    shop = Shop.objects.create(club=club, name="Mixed")
    make_rotation(club, shop, today, today + timedelta(days=2), "Dated")
    make_rotation(club, shop, today, None, "Undated")
    assert leaves_street_on(shop, today) is None


def test_leave_dates_batch_query_count(club, django_assert_num_queries):
    """leave_dates should use ONE query regardless of number of shops."""
    today = timezone.localdate()
    shops = [open_shop(club, f"Shop{i}", today, today + timedelta(days=i + 1)) for i in range(5)]
    with django_assert_num_queries(1):
        result = leave_dates(shops, today)
    assert len(result) == 5
    for shop in shops:
        assert result[shop.pk] == today + timedelta(days=shops.index(shop) + 1)


def test_closing_soon_on_window():
    today = date(2030, 1, 15)
    assert closing_soon_on(today, today) == today  # today
    assert closing_soon_on(today + timedelta(days=1), today) == today + timedelta(days=1)
    assert closing_soon_on(today + timedelta(days=3), today) == today + timedelta(days=3)
    assert closing_soon_on(today + timedelta(days=4), today) is None  # 4 days = outside
    assert closing_soon_on(today + timedelta(days=10), today) is None
    assert closing_soon_on(today - timedelta(days=1), today) is None  # past
    assert closing_soon_on(None, today) is None


# --- Street page tests ---


def test_street_shows_open_until_when_10_days_out(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "Staying", date(2030, 12, 10), date(2030, 12, 20))
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" not in body
    assert "Open until 20 Dec" in body
    assert shop.name in body


def test_street_shows_days_left_in_closing_window(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "GoingSoon", date(2030, 12, 10), date(2030, 12, 12))
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" in body
    assert "Closing soon" in body
    # Leave date 12 Dec counts as an open day: 3 days left.
    assert "3 days left" in body
    assert "(open until 12 Dec)" in body
    assert shop.name in body


def test_street_shows_last_day_on_leave_date(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "LastDay", date(2030, 12, 10), date(2030, 12, 10))
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" in body
    assert "Last day" in body
    assert "(open until 10 Dec)" in body
    assert shop.name in body


def test_street_uses_latest_close_date_two_rotations(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = Shop.objects.create(club=club, name="TwoRotations")
    make_rotation(club, shop, date(2030, 12, 10), date(2030, 12, 12), "Soon")
    make_rotation(club, shop, date(2030, 12, 10), date(2030, 12, 20), "Later")
    body = login(player).get(street_url(club)).content.decode()
    # Latest is 20 days out, so no ribbon and the "open until" date is the 20th.
    assert "wm-closing-ribbon" not in body
    assert "Open until 20 Dec" in body


def test_street_ribbon_shows_with_latest_of_1_and_3_days(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = Shop.objects.create(club=club, name="TwoSoon")
    make_rotation(club, shop, date(2030, 12, 10), date(2030, 12, 11), "VerySoon")
    make_rotation(club, shop, date(2030, 12, 10), date(2030, 12, 13), "JustInTime")
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" in body
    # Latest is 13 Dec: 4 days left (10th counts as a day).
    assert "4 days left" in body
    assert "(open until 13 Dec)" in body
    # Notice on detail page should show the 3-day date
    detail_body = login(player).get(detail_url(club, shop)).content.decode()
    assert "4 days left" in detail_body
    assert "(until 13 Dec)" in detail_body


def test_street_hidden_when_closes_in_10_days(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "NotClosingSoon", date(2030, 12, 10), date(2030, 12, 20))
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" not in body
    assert "wm-leave-note--soon" not in body
    assert "Open until 20 Dec" in body
    assert shop.name in body


def test_street_hidden_when_undated_rotation(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "AlwaysOpen", date(2030, 12, 10), close_date=None)
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" not in body
    assert "wm-leave-note" not in body
    assert shop.name in body


def test_street_closed_shop_not_on_street_no_note(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "WasOpen", date(2030, 11, 30), date(2030, 12, 9))
    body = login(player).get(street_url(club)).content.decode()
    assert shop.name not in body
    assert "wm-closing-ribbon" not in body
    assert "wm-leave-note" not in body


def test_street_future_rotation_not_on_street_no_note(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = open_shop(club, "FutureShop", date(2030, 12, 15), date(2030, 12, 20))
    body = login(player).get(street_url(club)).content.decode()
    assert shop.name not in body
    assert "wm-closing-ribbon" not in body
    assert "wm-leave-note" not in body


def test_street_player_stall_no_note_even_when_shop_has_one(login, player, club, item, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    # Club shop with a note
    open_shop(club, "ClubShop", date(2030, 12, 10), date(2030, 12, 12))
    # Player stall
    from accounts.models import Membership
    from ledger.services import Line, record
    from player_characters.models import Character, JunkMark

    owner = Membership.objects.get(user=player, club=club)
    stall = Character.objects.create(club=club, owner=owner, name="StallOwner", shop_open=True)
    record(stall, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=stall, item=item, quantity=1)

    body = login(player).get(street_url(club)).content.decode()
    # Exactly one ribbon and one note, both for the club shop
    assert body.count("wm-closing-ribbon") == 1
    assert body.count('class="wm-leave-note') == 1
    assert "ClubShop" in body
    assert "StallOwner's stall" in body


def test_street_past_rotation_plus_undated_shows_no_note(login, player, club, monkeypatch):
    monkeypatch.setattr("shops.views.browse.club_today", lambda club: date(2030, 12, 10))
    # The "ending" badge would replace the note this test checks.
    monkeypatch.setattr("shops.views.browse.IndexView._lot_badge", lambda *a, **k: None)
    # shop_tags still reads the server date until its own task moves it.
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: date(2030, 12, 10))
    shop = Shop.objects.create(club=club, name="PastAndUndated")
    make_rotation(club, shop, date(2030, 11, 30), date(2030, 12, 9), "Past")
    make_rotation(club, shop, date(2030, 12, 10), None, "Forever")
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" not in body
    assert "wm-leave-note" not in body


# --- Street: query count stays flat ---


def test_street_leave_date_query_count_does_not_grow(login, player, club):
    """The street keeps ONE leave-dates query however many shops there are."""
    today = timezone.localdate()
    client = login(player)
    open_shop(club, "Shop0", today, today + timedelta(days=1))

    def query_count():
        with CaptureQueriesContext(connection) as ctx:
            client.get(street_url(club))
        return len(ctx.captured_queries)

    # Warmup render: triggers one-off context-processor queries.
    client.get(street_url(club))
    one_count = query_count()
    for i in range(1, 5):
        open_shop(club, f"Shop{i}", today, today + timedelta(days=i + 1))
    five_count = query_count()
    assert one_count == five_count


# --- Detail page tests ---


def test_detail_shows_leave_notice_when_closes_in_2_days(login, player, club):
    today = timezone.localdate()
    shop = open_shop(club, "ClosingSoon", today, today + timedelta(days=2))
    body = login(player).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-closing-soon" in body
    assert "3 days left" in body
    assert "(until" in body
    assert (today + timedelta(days=2)).strftime("%-d %b") in body


def test_detail_shows_open_until_when_10_days_out(login, player, club):
    today = timezone.localdate()
    shop = open_shop(club, "NotClosingSoon", today, today + timedelta(days=10))
    body = login(player).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-leave-note" in body
    assert "wm-shop-closing-soon" not in body
    assert "Open until" in body
    assert (today + timedelta(days=10)).strftime("%-d %b") in body


def test_detail_hidden_when_undated_rotation(login, player, club):
    today = timezone.localdate()
    shop = open_shop(club, "AlwaysOpen", today, close_date=None)
    body = login(player).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-closing-soon" not in body
    assert "wm-shop-leave-note" not in body
    assert "Open until" not in body


def test_detail_uses_latest_close_date(login, player, club):
    today = timezone.localdate()
    shop = Shop.objects.create(club=club, name="TwoRotations")
    make_rotation(club, shop, today, today + timedelta(days=2), "Soon")
    make_rotation(club, shop, today, today + timedelta(days=20), "Later")
    body = login(player).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-closing-soon" not in body
    assert "Open until" in body
    assert (today + timedelta(days=20)).strftime("%-d %b") in body


def test_detail_shows_latest_of_1_and_3_days(login, player, club):
    today = timezone.localdate()
    shop = Shop.objects.create(club=club, name="TwoSoon")
    make_rotation(club, shop, today, today + timedelta(days=1), "VerySoon")
    make_rotation(club, shop, today, today + timedelta(days=3), "JustInTime")
    body = login(player).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-closing-soon" in body
    assert "4 days left" in body
    assert "(until" in body
    assert (today + timedelta(days=3)).strftime("%-d %b") in body


def test_closed_shop_detail_no_notice_for_admin(login, club_admin, club):
    today = timezone.localdate()
    shop = open_shop(club, "WasOpen", today - timedelta(days=10), today - timedelta(days=1))
    body = login(club_admin).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-closing-soon" not in body
    assert "wm-shop-leave-note" not in body
    # Should show "Closed" badge
    assert "wm-shop-closed" in body


def test_past_rotation_plus_undated_no_note(login, player, club):
    today = timezone.localdate()
    shop = Shop.objects.create(club=club, name="PastAndUndated")
    make_rotation(club, shop, today - timedelta(days=10), today - timedelta(days=1), "Past")
    make_rotation(club, shop, today, None, "Forever")
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" not in body
    assert "wm-leave-note" not in body
    detail_body = login(player).get(detail_url(club, shop)).content.decode()
    assert "wm-shop-closing-soon" not in detail_body
    assert "wm-shop-leave-note" not in detail_body


# --- Boundary tests ---


@pytest.mark.parametrize("days_ahead", [0, 1, 2, 3])
def test_boundary_days_inclusive_show_ribbon(login, player, club, days_ahead):
    today = timezone.localdate()
    open_shop(club, f"Boundary{days_ahead}", today, today + timedelta(days=days_ahead))
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" in body, f"Day {days_ahead} should show ribbon"


@pytest.mark.parametrize("days_ahead", [4, 5, 10])
def test_boundary_days_exclusive_hide_ribbon(login, player, club, days_ahead):
    today = timezone.localdate()
    open_shop(club, f"Boundary{days_ahead}", today, today + timedelta(days=days_ahead))
    body = login(player).get(street_url(club)).content.decode()
    assert "wm-closing-ribbon" not in body, f"Day {days_ahead} should not show ribbon"
