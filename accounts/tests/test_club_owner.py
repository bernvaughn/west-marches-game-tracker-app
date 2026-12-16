from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from sandbox.models import DemoSandbox

pytestmark = pytest.mark.django_db

NEW = "site_club_new"


def _post(client, **over):
    data = {
        "name": "Club C",
        "slug": "",
        "admin_email": "boss@example.com",
        "admin_display_name": "Boss",
        "timezone": "UTC",
    }
    data.update(over)
    return client.post(reverse(NEW), data)


def _user(email, plan="free"):
    return User.objects.create_user(email, password="pw", plan=plan)


def _own(user, n, **extra):
    return [
        Club.objects.create(
            name=f"{user.email}-{i}", slug=f"{user.email.split('@')[0]}-{i}", owner=user, **extra
        )
        for i in range(n)
    ]


@pytest.mark.story("U375")
def test_owner_defaults_to_new_admin(site_admin, login):
    _post(login(site_admin))
    club = Club.objects.get(slug="club-c")
    assert club.owner == User.objects.get(email="boss@example.com")


@pytest.mark.story("U375")
def test_owner_defaults_to_existing_admin(site_admin, login):
    boss = _user("boss@example.com")
    _post(login(site_admin), confirm_existing="1")
    assert Club.objects.get(slug="club-c").owner == boss


@pytest.mark.story("U375")
def test_owner_by_email(site_admin, login):
    other = _user("other@example.com")
    _post(login(site_admin), owner_email="Other@Example.com")
    club = Club.objects.get(slug="club-c")
    assert club.owner == other
    boss = User.objects.get(email="boss@example.com")
    assert Membership.objects.get(user=boss, club=club).is_club_admin


@pytest.mark.story("U375")
def test_unknown_owner_email_refused(site_admin, login):
    r = _post(login(site_admin), owner_email="nobody@example.com")
    assert "owner_email" in r.context["form"].errors
    assert not Club.objects.exists()


@pytest.mark.story("U378")
def test_owner_at_limit_refused(site_admin, login):
    other = _user("other@example.com")
    _own(other, 1)
    users = User.objects.count()
    r = _post(login(site_admin), owner_email="other@example.com")
    assert r.context["limit_message"]
    body = r.content.decode()
    assert "See the plans" in body and "/plans/" in body
    assert Club.objects.count() == 1
    assert User.objects.count() == users
    assert not Membership.objects.exists()


@pytest.mark.story("U378")
def test_one_under_limit_allowed(site_admin, login):
    plus = _user("plus@example.com", plan="plus")
    _own(plus, 2)
    free = _user("free@example.com")
    c = login(site_admin)
    _post(c, owner_email="plus@example.com")
    _post(c, name="Club D", owner_email="free@example.com", confirm_existing="1")
    assert Club.objects.get(slug="club-c").owner == plus
    assert Club.objects.get(slug="club-d").owner == free


@pytest.mark.story("U378")
def test_archived_club_counts(site_admin, login):
    other = _user("other@example.com")
    _own(other, 1, archived_at=timezone.now())
    r = _post(login(site_admin), owner_email="other@example.com")
    assert r.context["limit_message"]
    assert not Club.objects.filter(slug="club-c").exists()


@pytest.mark.story("U378")
def test_sandbox_club_does_not_count(site_admin, login):
    other = _user("other@example.com")
    visitor = _user("visitor@example.com")
    (sb,) = _own(other, 1)
    DemoSandbox.objects.create(slot=1, club=sb, visitor=visitor)
    _post(login(site_admin), owner_email="other@example.com")
    assert Club.objects.get(slug="club-c").owner == other


@pytest.mark.story("U378")
def test_existing_admin_without_room_refused_before_confirm(site_admin, login):
    boss = _user("boss@example.com")
    _own(boss, 1)
    r = _post(login(site_admin))
    assert r.context["limit_message"]
    assert "existing_user" not in r.context


@pytest.mark.story("U375")
def test_list_shows_owner_and_plan(site_admin, login):
    plus = _user("plus@example.com", plan="plus")
    _own(plus, 1)
    Club.objects.create(name="Orphan", slug="orphan")
    (sb,) = _own(_user("sb@example.com"), 1)
    DemoSandbox.objects.create(slot=1, club=sb, visitor=_user("v@example.com"))
    body = login(site_admin).get(reverse("site_clubs")).content.decode()
    assert "plus@example.com" in body
    assert "Plus" in body
    assert "Demo sandbox" in body
    assert "No owner" in body


@pytest.mark.story("U375")
def test_assign_command(site_admin):
    sb = Club.objects.create(name="Sandbox", slug="sandbox")
    DemoSandbox.objects.create(slot=1, club=sb, visitor=_user("v@example.com"))
    other = _user("other@example.com")
    owned = Club.objects.create(name="Owned", slug="owned", owner=other)
    free = Club.objects.create(name="Free", slug="free")

    def run(*args):
        out = StringIO()
        call_command("assign_club_owners", "--owner", "site@example.com", *args, stdout=out)
        return out.getvalue()

    assert "Dry run" in run()
    free.refresh_from_db()
    assert free.owner is None
    run("--apply")
    run("--apply")
    free.refresh_from_db()
    owned.refresh_from_db()
    sb.refresh_from_db()
    assert free.owner == site_admin
    assert owned.owner == other
    assert sb.owner is None
    assert "No clubs without an owner." in run()
    with pytest.raises(CommandError):
        call_command("assign_club_owners", "--owner", "no@example.com", stdout=StringIO())
