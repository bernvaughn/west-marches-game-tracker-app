import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, Plan, User
from sandbox.models import DemoSandbox
from tests.html_utils import visible_text

pytestmark = pytest.mark.django_db


def _owner(email="owner@example.com", plan=Plan.PLUS):
    return User.objects.create_user(email, password="pw", display_name="Olive", plan=plan)


def _post(client, user, plan, **extra):
    return client.post(reverse("site_account_plan", args=[user.pk]), {"plan": plan, **extra})


@pytest.mark.story("U376")
def test_anonymous_redirects(client):
    assert client.get(reverse("site_accounts")).status_code == 302


@pytest.mark.story("U376")
def test_non_admins_get_403(login, player, club_admin):
    target = _owner()
    for user in (player, club_admin):
        c = login(user)
        assert c.get(reverse("site_accounts")).status_code == 403
        assert _post(c, target, "free").status_code == 403
    target.refresh_from_db()
    assert target.plan == Plan.PLUS


@pytest.mark.story("U376")
def test_list_shows_columns_and_search(login, site_admin, club):
    owner = _owner()
    club.owner = owner
    club.save()
    box = Club.objects.create(name="Box", slug="box", owner=owner)
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(club=box, visitor=visitor, slot=1)
    c = login(site_admin)
    text = visible_text(c.get(reverse("site_accounts")).content.decode())
    assert "owner@example.com" in text and "Olive" in text and "Plus" in text
    row = next(u for u in c.get(reverse("site_accounts")).context["page_obj"] if u == owner)
    assert row.owned == 1
    found = c.get(reverse("site_accounts"), {"q": "owner@"}).context["page_obj"]
    assert [u.email for u in found] == ["owner@example.com"]


@pytest.mark.story("U376")
@pytest.mark.parametrize("plan", ["free", "plus", "max", "unlimited"])
def test_set_each_plan(login, site_admin, plan):
    target = _owner(plan=Plan.FREE if plan != "free" else Plan.MAX)
    c = login(site_admin)
    resp = _post(c, target, plan, q="owner")
    assert resp.status_code == 302 and resp.url.endswith("?q=owner")
    target.refresh_from_db()
    assert target.plan == plan
    assert "is now on the" in visible_text(c.get(resp.url).content.decode())


@pytest.mark.story("U376")
def test_invalid_plan(login, site_admin):
    target = _owner()
    assert _post(login(site_admin), target, "gold").status_code == 400
    target.refresh_from_db()
    assert target.plan == Plan.PLUS


@pytest.mark.story("U376")
def test_downgrade_changes_nothing_else(login, site_admin, player):
    owner = _owner(plan=Plan.UNLIMITED)
    clubs = [Club.objects.create(name=f"K{i}", slug=f"k{i}", owner=owner) for i in range(2)]
    Membership.objects.create(user=player, club=clubs[0])
    before = list(Club.objects.filter(owner=owner).values())
    members = Membership.objects.count()
    c = login(site_admin)
    resp = _post(c, owner, "free")
    assert "Nothing was removed" in visible_text(c.get(resp.url).content.decode())
    assert list(Club.objects.filter(owner=owner).values()) == before
    assert Membership.objects.count() == members


@pytest.mark.story("U377")
def test_badge_on_home_and_club_home(login, club, club_admin):
    club.owner = _owner()
    club.save()
    c = login(club_admin)
    assert "Plus plan" in visible_text(c.get(reverse("home")).content.decode())
    text = visible_text(c.get(reverse("club_home", args=[club.slug])).content.decode())
    assert "Plus plan" in text and "Olive" in text and "owner@example.com" not in text


@pytest.mark.story("U377")
def test_no_badge_for_sandbox_or_ownerless(login, club, club_admin):
    c = login(club_admin)
    assert "plan" not in visible_text(c.get(reverse("home")).content.decode()).replace("plans", "")
    club.owner = _owner()
    club.save()
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(club=club, visitor=visitor, slot=1, claimed_at=timezone.now())
    assert "Plus plan" not in visible_text(c.get(reverse("home")).content.decode())
    assert "Plus plan" not in visible_text(
        c.get(reverse("club_home", args=[club.slug])).content.decode()
    )


@pytest.mark.story("U377")
def test_home_query_count_flat_with_owners():
    def count(n):
        u = User.objects.create_user(f"u{n}@x.com", password="pw")
        owner = _owner(f"o{n}@x.com")
        for i in range(n):
            c = Club.objects.create(name=f"C{n}{i}", slug=f"c{n}{i}", owner=owner)
            Membership.objects.create(user=u, club=c)
        client = Client()
        client.force_login(u)
        client.get(reverse("home"))
        with CaptureQueriesContext(connection) as ctx:
            client.get(reverse("home"))
        return len(ctx)

    assert abs(count(1) - count(4)) <= 2


@pytest.mark.story("U376")
def test_links_for_superuser_only(login, site_admin, player):
    url = reverse("site_accounts")
    assert url in login(site_admin).get(reverse("home")).content.decode()
    assert url not in login(player).get(reverse("home")).content.decode()
