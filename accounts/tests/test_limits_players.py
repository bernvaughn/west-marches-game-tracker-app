import pytest
from django.urls import reverse

from accounts.models import Membership, User, WhitelistEntry
from accounts.passwords import get_or_create_member
from accounts.plan_limits import LimitReached
from player_characters.models import Character
from sandbox.models import DemoSandbox

pytestmark = pytest.mark.django_db


@pytest.fixture
def free_club(club, club_admin):
    owner = User.objects.create_user("owner@example.com", password="pw", plan="free")
    club.owner = owner
    club.save()
    return club


def fill_members(club, total):
    n = Membership.objects.filter(club=club).count()
    for i in range(n, total):
        u = User.objects.create_user(f"fill{i}@example.com", password="pw")
        Membership.objects.create(user=u, club=club)


def invite(client, club, email="new@example.com", **extra):
    data = {"email": email, "display_name": "New", **extra}
    return client.post(reverse("accounts:whitelist", kwargs={"club_slug": club.slug}), data)


@pytest.mark.story("U379")
def test_tenth_player_allowed(free_club, club_admin_client):
    fill_members(free_club, 9)
    resp = invite(club_admin_client, free_club)
    assert b"See the plans" not in resp.content
    assert Membership.objects.filter(club=free_club).count() == 10


@pytest.mark.story("U379")
def test_eleventh_player_refused_leaves_no_rows(free_club, club_admin_client):
    fill_members(free_club, 10)
    resp = invite(club_admin_client, free_club)
    assert resp.status_code == 200
    assert b"See the plans" in resp.content
    assert not User.objects.filter(email="new@example.com").exists()
    assert not WhitelistEntry.objects.filter(club=free_club).exists()
    assert Membership.objects.filter(club=free_club).count() == 10


@pytest.mark.story("U379")
def test_existing_member_reinvite_not_checked(free_club, club_admin_client, player):
    fill_members(free_club, 10)
    resp = invite(club_admin_client, free_club, email=player.email)
    assert resp.status_code == 302
    assert Membership.objects.filter(club=free_club).count() == 10


@pytest.mark.story("U379")
def test_existing_member_at_limit_via_service(free_club, player):
    fill_members(free_club, 10)
    membership, _ = get_or_create_member(free_club, player.email)
    assert membership.club == free_club
    with pytest.raises(LimitReached):
        get_or_create_member(free_club, "brand-new@example.com")


@pytest.mark.story("U379")
def test_invite_with_character_refused_when_characters_full(free_club, club_admin_client):
    owner = Membership.objects.filter(club=free_club).first()
    for i in range(15):
        Character.objects.create(club=free_club, owner=owner, name=f"c{i}")
    resp = invite(club_admin_client, free_club, character_name="Hero")
    assert resp.status_code == 200
    assert b"See the plans" in resp.content
    assert not User.objects.filter(email="new@example.com").exists()
    assert not WhitelistEntry.objects.filter(club=free_club).exists()


@pytest.mark.story("U380")
def test_over_limit_club_keeps_all_members(free_club, club_admin_client):
    fill_members(free_club, 12)
    resp = club_admin_client.get(reverse("accounts:whitelist", kwargs={"club_slug": "club-a"}))
    assert resp.status_code == 200
    assert Membership.objects.filter(club=free_club).count() == 12


@pytest.mark.story("U390")
def test_sandbox_club_has_no_limit(free_club):
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(club=free_club, visitor=visitor, slot=1)
    fill_members(free_club, 12)
    membership, _ = get_or_create_member(free_club, "extra@example.com")
    assert membership.pk
