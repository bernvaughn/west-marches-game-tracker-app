import datetime
from html import unescape

import pytest
from django.apps import apps
from django.template.loader import render_to_string
from django.utils import timezone

from accounts import plan_limits as pl
from accounts.models import Club, ClubTransfer, Membership, User
from accounts.plan_backfill import backfill_owners
from config import plans
from downtime.models import DowntimeAction
from items.models import Item
from player_characters.models import Character
from quests.models import Quest
from sandbox.models import DemoSandbox
from shops.models import Shop

pytestmark = pytest.mark.django_db

SMALL = {
    plans.FREE: {"clubs": 1, "players": 2, "characters": 3, "items": 4, "town": 5},
    plans.PLUS: {"clubs": 2, "players": 3, "characters": 4, "items": 5, "town": 6},
    plans.MAX: {"clubs": 3, "players": 4, "characters": 5, "items": 6, "town": 7},
    plans.UNLIMITED: dict.fromkeys(plans.RESOURCES),
}


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(plans, "LIMITS", SMALL)


def make_user(email="o@example.com", plan=plans.FREE, **kw):
    return User.objects.create_user(email, password="pw", plan=plan, **kw)


def make_club(owner=None, slug="c1", **kw):
    return Club.objects.create(name=f"Club {slug}", slug=slug, owner=owner, **kw)


def member(club, n):
    u = make_user(f"m{club.pk}-{n}@example.com")
    return Membership.objects.create(user=u, club=club)


def fill(club, resource, count):
    for i in range(count):
        if resource == "players":
            member(club, Membership.objects.filter(club=club).count())
        elif resource == "characters":
            m = Membership.objects.filter(club=club).first() or member(club, 0)
            Character.objects.create(club=club, owner=m, name=f"c{i}")
        elif resource == "items":
            Item.objects.create(club=club, name=f"i{i}")
        else:
            Shop.objects.create(club=club, name=f"s{i}")


def raise_to(club, resource, count):
    """Fill a resource up to ``count`` rows in total."""
    fill(club, resource, count - pl.usage(club)[resource])


def sandbox_club(slug="sb"):
    club = make_club(owner=make_user(f"{slug}@example.com", plans.FREE), slug=slug)
    DemoSandbox.objects.create(club=club, visitor=club.owner, slot=1)
    return club


@pytest.mark.story("U379")
@pytest.mark.parametrize("plan", [plans.FREE, plans.PLUS, plans.MAX])
@pytest.mark.parametrize("resource", plans.CLUB_RESOURCES)
def test_can_add_at_limit_and_one_over(small, plan, resource):
    club = make_club(make_user(plan=plan))
    limit = SMALL[plan][resource]
    raise_to(club, resource, limit - 1)
    assert pl.can_add(club, resource).ok
    assert not pl.can_add(club, resource, 2).ok
    fill(club, resource, 1)
    check = pl.can_add(club, resource)
    assert not check.ok
    assert (check.used, check.limit, check.plan) == (limit, limit, plan)


@pytest.mark.story("U379")
def test_real_numbers_are_read():
    club = make_club(make_user())
    raise_to(club, "players", 10)
    assert not pl.can_add(club, "players").ok
    assert pl.can_add(club, "characters").ok


@pytest.mark.story("U379")
def test_unknown_resource_is_an_error():
    with pytest.raises(ValueError):
        pl.can_add(make_club(make_user()), "clubs")


@pytest.mark.story("U379")
def test_usage_counts_only_live_rows(small):
    club = make_club(make_user())
    other = make_club(make_user("x@example.com"), slug="other")
    m = member(club, 0)
    Character.objects.create(club=club, owner=m, name="live")
    Character.objects.create(club=club, owner=m, name="dead", died_on=datetime.date(2024, 1, 1))
    Character.objects.create(club=club, owner=m, name="arch", archived_at=timezone.now())
    Item.objects.create(club=club, name="a")
    Item.objects.create(club=club, name="b", retired=True)
    Shop.objects.create(club=club, name="shop")
    DowntimeAction.objects.create(club=club, name="dt")
    Quest.objects.create(club=club, name="q", end_date=datetime.date(2020, 1, 1))
    fill(other, "items", 2)
    fill(other, "town", 2)
    assert pl.usage(club) == {"players": 1, "characters": 1, "items": 1, "town": 3}


@pytest.mark.story("U380")
def test_over_limit_club_fails_only_that_resource(small):
    club = make_club(make_user())
    raise_to(club, "players", 3)
    before = pl.usage(club)
    assert not pl.can_add(club, "players").ok
    assert pl.can_add(club, "items").ok
    assert pl.can_add(club, "town").ok
    assert pl.usage(club) == before


@pytest.mark.story("U390")
def test_unlimited_cases(small, settings):
    owner = make_user(plan=plans.UNLIMITED)
    club = make_club(owner)
    raise_to(club, "players", 20)
    assert pl.can_add(club, "players").ok
    assert pl.effective_plan(make_club(None, slug="none")) == plans.UNLIMITED
    sb = sandbox_club()
    assert pl.effective_plan(sb) == plans.UNLIMITED
    assert pl.can_add(sb, "players", 99).ok
    free_club = make_club(make_user("f@example.com"), slug="f")
    raise_to(free_club, "players", 2)
    assert not pl.can_add(free_club, "players").ok
    settings.DEMO_MODE = True
    assert pl.can_add(free_club, "players").ok
    assert pl.plan_for_user(free_club.owner) == plans.UNLIMITED
    assert pl.can_own_another_club(free_club.owner).ok


@pytest.mark.story("U390")
def test_effective_plan_is_memoized_per_instance(django_assert_num_queries):
    club = make_club(make_user(plan=plans.PLUS))
    assert pl.effective_plan(club) == plans.PLUS
    with django_assert_num_queries(0):
        assert pl.effective_plan(club) == plans.PLUS
    club.owner = make_user("n@example.com", plan=plans.MAX)
    assert pl.effective_plan(club) == plans.MAX


@pytest.mark.story("U378")
@pytest.mark.parametrize("plan", [plans.FREE, plans.PLUS, plans.MAX])
def test_club_count_at_limit_and_one_over(small, plan):
    owner = make_user(plan=plan)
    limit = SMALL[plan]["clubs"]
    for i in range(limit - 1):
        make_club(owner, slug=f"k{i}")
    assert pl.can_own_another_club(owner).ok
    make_club(owner, slug="last", archived_at=timezone.now())
    assert not pl.can_own_another_club(owner).ok
    with pytest.raises(pl.LimitReached):
        pl.require_club_room(owner)


@pytest.mark.story("U378")
def test_sandbox_club_not_counted_and_unlimited_owner():
    owner = make_user()
    sb = make_club(owner, slug="sb")
    DemoSandbox.objects.create(club=sb, visitor=make_user("v@example.com"), slot=1)
    assert pl.owned_club_count(owner) == 0
    assert pl.can_own_another_club(owner).ok
    assert pl.can_own_another_club(make_user("u@example.com", plans.UNLIMITED)).ok


@pytest.mark.story("U378")
def test_club_message_uses_singular():
    owner = make_user()
    make_club(owner)
    with pytest.raises(pl.LimitReached) as exc:
        pl.require_club_room(owner)
    assert str(exc.value) == "You have reached the Free plan's limit of 1 club."


@pytest.mark.story("U379")
def test_require_room_message_and_partial():
    club = make_club(make_user())
    club.name = "Ash Club"
    raise_to(club, "players", 10)
    with pytest.raises(pl.LimitReached) as exc:
        pl.require_room(club, "players")
    assert exc.value.message == "Ash Club has reached the Free plan's limit of 10 players."
    html = render_to_string("partials/plan_notice.html", {"message": exc.value.message})
    assert exc.value.message in unescape(html) and "See the plans" in html and "/plans/" in html
    assert pl.require_room(club, "items").ok


@pytest.mark.story("U379")
def test_smallest_fitting_plan(small):
    club = make_club(make_user())
    raise_to(club, "players", 2)
    assert pl.smallest_fitting_plan(club) == plans.FREE
    fill(club, "players", 1)
    assert pl.smallest_fitting_plan(club) == plans.PLUS
    fill(club, "players", 1)
    assert pl.smallest_fitting_plan(club) == plans.MAX
    fill(club, "players", 1)
    assert pl.smallest_fitting_plan(club) is None


@pytest.mark.story("U382")
def test_plan_allows(small):
    free = make_club(make_user())
    plus = make_club(make_user("p@example.com", plans.PLUS), slug="p")
    for key in plans.PLAN_FEATURES:
        assert not pl.plan_allows(free, key)
        assert pl.plan_allows(plus, key)
    assert pl.plan_allows(free, "shops")
    assert pl.needs_plus_message("Quests") == "Quests needs the Plus plan."


@pytest.mark.story("U375")
def test_backfill_owners_with_superuser():
    low = make_user("a@example.com", is_superuser=True)
    make_user("b@example.com", is_superuser=True)
    make_user("off@example.com", is_superuser=True, is_active=False)
    plain = make_club(slug="plain")
    owned_by = make_user("own@example.com")
    owned = make_club(owned_by, slug="owned")
    sb = make_club(slug="sb")
    DemoSandbox.objects.create(club=sb, visitor=make_user("v@example.com"), slot=1)
    backfill_owners(apps)
    backfill_owners(apps)
    for c in (plain, owned, sb):
        c.refresh_from_db()
    low.refresh_from_db()
    assert plain.owner == low and owned.owner == owned_by and sb.owner is None
    assert low.plan == plans.UNLIMITED


@pytest.mark.story("U375")
def test_backfill_owners_without_superuser():
    club = make_club()
    backfill_owners(apps)
    club.refresh_from_db()
    assert club.owner is None
    assert not User.objects.filter(plan=plans.UNLIMITED).exists()


@pytest.mark.story("U375")
def test_archive_dates_and_transfer_expiry():
    club = make_club()
    assert not club.is_archived and club.delete_on is None
    club.archived_at = timezone.now()
    assert club.is_archived
    assert club.delete_on == club.archived_at + datetime.timedelta(days=30)
    u = make_user()
    t = ClubTransfer.objects.create(
        club=club, club_name=club.name, club_slug=club.slug,
        from_owner=u, to_owner=u, created_by=u,
    )  # fmt: skip
    assert t.expires_at == t.created_at + datetime.timedelta(days=7)
    assert t.status == ClubTransfer.Status.PENDING
