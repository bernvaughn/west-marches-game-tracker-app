"""The one New and Ending rule (U1006)."""

from datetime import UTC, date, datetime

import pytest
from django.template.loader import render_to_string

from accounts.features import set_feature
from core.whats_new import Badge, badge, collect, local_day, opened_on, shop_windows, since_day
from downtime.models import DowntimeAction
from quests.models import Quest
from shops.models import Rotation, Shop

pytestmark = pytest.mark.story("U1006")

TODAY = date(2026, 3, 10)


def d(day):
    return date(2026, 3, day)


@pytest.mark.parametrize(
    ("opened", "ends", "since", "expected"),
    [
        (d(9), None, d(8), ("new", "New")),
        (d(8), None, d(8), None),
        (d(9), None, None, None),
        (d(1), d(17), d(8), ("ending", "Ends in 7 days")),
        (d(1), d(18), d(8), None),
        (d(1), d(11), d(8), ("ending", "Ends tomorrow")),
        (d(1), d(10), d(8), ("ending", "Ends today")),
        (d(9), d(12), d(8), ("ending", "Ends in 2 days")),
        (d(1), d(9), d(8), None),
    ],
)
def test_badge_table(opened, ends, since, expected):
    result = badge(opened, ends, since, TODAY)
    assert (result and (result.kind, result.label)) == expected


def test_badge_rejects_datetime_since():
    with pytest.raises(TypeError, match="local_day"):
        badge(d(9), None, datetime(2026, 3, 8, tzinfo=UTC), TODAY)


def test_local_day_time_zone_edge(club):
    visit = datetime(2026, 3, 1, 23, 30, tzinfo=UTC)
    club.timezone = "Pacific/Auckland"
    assert local_day(club, visit) == date(2026, 3, 2)
    assert badge(date(2026, 3, 2), None, local_day(club, visit), TODAY) is None
    club.timezone = "UTC"
    assert badge(date(2026, 3, 2), None, local_day(club, visit), TODAY).kind == "new"


@pytest.mark.django_db
def test_opened_on(club):
    dated = Quest.objects.create(club=club, name="Dated", start_date=d(3))
    undated = Quest.objects.create(club=club, name="Undated")
    Quest.objects.filter(pk=undated.pk).update(created=datetime(2026, 3, 1, 23, 30, tzinfo=UTC))
    undated.refresh_from_db()
    club.timezone = "Pacific/Auckland"
    assert opened_on(dated, club) == d(3)
    assert opened_on(undated, club) == d(2)
    undated.created = None
    assert opened_on(undated, club) is None


def _rotation(club, name, open_date, close_date, *shops):
    rotation = Rotation.objects.create(
        club=club, name=name, open_date=open_date, close_date=close_date
    )
    rotation.shops.add(*shops)
    return rotation


@pytest.mark.django_db
def test_shop_windows(club, django_assert_num_queries):
    a = Shop.objects.create(club=club, name="A")
    b = Shop.objects.create(club=club, name="B")
    c = Shop.objects.create(club=club, name="C")
    _rotation(club, "r1", d(1), d(12), a)
    _rotation(club, "r2", d(5), d(20), a)
    _rotation(club, "r3", d(2), None, b)
    _rotation(club, "closed", d(1), d(5), c)
    _rotation(club, "future", d(15), None, c)
    with django_assert_num_queries(1):
        result = shop_windows(club, TODAY, [a, b, c])
    assert result == {a.pk: (d(5), d(20)), b.pk: (d(2), None)}
    with django_assert_num_queries(0):
        assert shop_windows(club, TODAY, []) == {}


def _names(entries):
    return [e.name for e in entries]


@pytest.mark.django_db
def test_collect(club):
    since = datetime(2026, 3, 8, 12, tzinfo=UTC)
    Quest.objects.create(club=club, name="New quest", start_date=d(9))
    Quest.objects.create(club=club, name="Old quest", start_date=d(1))
    Quest.objects.create(club=club, name="Upcoming", start_date=d(20))
    Quest.objects.create(club=club, name="Ended", start_date=d(1), end_date=d(9))
    Quest.objects.create(club=club, name="Held", start_date=d(9), held_by_goal=True)
    Quest.objects.create(club=club, name="Full", start_date=d(9), max_completions=0)
    DowntimeAction.objects.create(club=club, name="Ending job", start_date=d(1), end_date=d(11))
    shop = Shop.objects.create(club=club, name="New shop")
    Shop.objects.create(club=club, name="Closed shop")
    _rotation(club, "now", d(9), None, shop)

    result = collect(club, since, TODAY)

    assert _names(result["new"]) == ["New quest", "New shop"]
    quest = next(e for e in result["new"] if e.kind == "quest")
    assert quest.opened == d(9)
    assert quest.url.startswith("/")
    assert _names(result["ending"]) == ["Ending job"]
    job = result["ending"][0]
    assert (job.kind, job.ends, job.url) == (
        "downtime",
        d(11),
        f"/c/{club.slug}/downtime/action/{DowntimeAction.objects.get(name='Ending job').pk}/",
    )
    assert job.line.startswith("Downtime action, ends ")
    assert collect(club, None, TODAY)["new"] == []


@pytest.mark.django_db
def test_collect_both_lists_and_features(club):
    since = d(8)
    Quest.objects.create(club=club, name="Both", start_date=d(9), end_date=d(12))
    result = collect(club, since, TODAY)
    assert _names(result["new"]) == ["Both"] == _names(result["ending"])
    set_feature(club, "quests", False)
    club.refresh_from_db()
    assert collect(club, since, TODAY) == {"new": [], "ending": []}


def test_partial_renders_text_and_hidden_prefix():
    html = render_to_string("core/_whats_new_badge.html", {"badge": Badge("ending", "Ends today")})
    assert "visually-hidden" in html
    assert "Status:" in html
    assert "Ends today" in html
    assert render_to_string("core/_whats_new_badge.html", {"badge": None}).strip() == ""


@pytest.mark.story("U1024")
def test_done_thing_has_no_new_but_keeps_ending():
    assert badge(d(9), None, d(8), TODAY, done=True) is None
    assert badge(d(9), d(12), d(8), TODAY, done=True).label == "Ends in 2 days"


@pytest.mark.django_db
@pytest.mark.story("U1024")
def test_since_day_falls_back_to_join_day(club, player):
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    Membership.objects.filter(pk=membership.pk).update(
        created=datetime(2026, 3, 2, 12, tzinfo=UTC), last_seen=None, seen_before_today=None
    )
    membership.refresh_from_db()
    assert since_day(membership, club) == d(2)
    assert since_day(None, club) is None


@pytest.mark.story("U247203")
def test_live_downtime_entry_opens_the_action_page(club):
    action = DowntimeAction.objects.create(
        club=club, name="Live job", start_date=d(1), end_date=d(11)
    )
    result = collect(club, None, TODAY)
    entry = next(e for e in result["ending"] if e.name == "Live job")
    assert entry.url == f"/c/{club.slug}/downtime/action/{action.pk}/"
