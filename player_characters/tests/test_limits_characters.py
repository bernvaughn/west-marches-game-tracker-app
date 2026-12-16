import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from accounts.plan_limits import LimitReached
from player_characters import life
from player_characters.models import Character
from sandbox.models import DemoSandbox

pytestmark = pytest.mark.django_db


@pytest.fixture
def free_club(club):
    club.owner = User.objects.create_user("owner@example.com", password="pw", plan="free")
    club.save()
    return club


@pytest.fixture
def owner_m(free_club, player):
    return Membership.objects.get(user=player, club=free_club)


def fill(club, owner, n, **kw):
    for i in range(n):
        Character.objects.create(club=club, owner=owner, name=f"f{i}", **kw)


def create(client, club, name="New"):
    url = reverse("characters:create", kwargs={"club_slug": club.slug})
    return client.post(url, {"name": name})


@pytest.mark.story("U379")
def test_fifteenth_living_allowed(free_club, owner_m, login, player):
    fill(free_club, owner_m, 14)
    resp = create(login(player), free_club)
    assert resp.status_code == 302
    assert Character.objects.filter(club=free_club).count() == 15


@pytest.mark.story("U379")
def test_sixteenth_refused(free_club, owner_m, login, player):
    fill(free_club, owner_m, 15)
    resp = create(login(player), free_club)
    assert resp.status_code == 200
    assert b"See the plans" in resp.content
    assert Character.objects.filter(club=free_club).count() == 15


@pytest.mark.story("U379")
def test_dead_and_archived_free_a_slot(free_club, owner_m, login, player):
    fill(free_club, owner_m, 13)
    Character.objects.create(club=free_club, owner=owner_m, name="d", died_on=datetime.date.today())
    Character.objects.create(club=free_club, owner=owner_m, name="a", archived_at=timezone.now())
    resp = create(login(player), free_club)
    assert resp.status_code == 302


@pytest.mark.story("U379")
def test_revive_and_unarchive_refused_at_limit(free_club, owner_m, club_admin_client):
    fill(free_club, owner_m, 15)
    dead = Character.objects.create(
        club=free_club, owner=owner_m, name="d", died_on=datetime.date.today()
    )
    arch = Character.objects.create(
        club=free_club, owner=owner_m, name="a", archived_at=timezone.now()
    )
    with pytest.raises(LimitReached):
        life.undo_death(dead, by=owner_m)
    with pytest.raises(LimitReached):
        life.unarchive(arch, by=owner_m)
    dead.refresh_from_db()
    arch.refresh_from_db()
    assert dead.is_dead
    assert arch.is_archived
    client = club_admin_client
    kw = {"club_slug": free_club.slug, "pk": dead.pk}
    resp = client.post(reverse("characters:death_undo", kwargs=kw), follow=True)
    assert b"See the plans" in resp.content
    kw["pk"] = arch.pk
    resp = client.post(reverse("characters:unarchive", kwargs=kw), {"note": ""})
    assert resp.status_code == 200
    assert b"See the plans" in resp.content


@pytest.mark.story("U379")
def test_reviving_archived_dead_character_allowed_at_limit(free_club, owner_m):
    fill(free_club, owner_m, 15)
    both = Character.objects.create(
        club=free_club,
        owner=owner_m,
        name="b",
        died_on=datetime.date.today(),
        archived_at=timezone.now(),
    )
    life.undo_death(both, by=owner_m)
    both.refresh_from_db()
    assert not both.is_dead


@pytest.mark.story("U380")
def test_over_limit_club_still_edits_and_lists(free_club, owner_m, club_admin_client):
    fill(free_club, owner_m, 17)
    c = Character.objects.first()
    client = club_admin_client
    resp = client.get(reverse("characters:detail", kwargs={"club_slug": "club-a", "pk": c.pk}))
    assert resp.status_code == 200
    resp = client.get(reverse("characters:index", kwargs={"club_slug": "club-a"}))
    assert resp.status_code == 200
    assert Character.objects.filter(club=free_club).count() == 17


@pytest.mark.story("U390")
def test_sandbox_club_has_no_limit(free_club, owner_m, login, player):
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(club=free_club, visitor=visitor, slot=1)
    fill(free_club, owner_m, 15)
    assert create(login(player), free_club).status_code == 302
