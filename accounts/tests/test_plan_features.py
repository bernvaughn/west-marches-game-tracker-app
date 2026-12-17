import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.features import (
    clubs_with_feature,
    feature_enabled,
    feature_locked_by_plan,
    set_feature,
)
from accounts.models import Club, Membership, User
from config import plans
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U382")]

LOCKED_URLS = ["quests:index", "map:index", "pets:corral", "newsletter:archive"]
OPEN_KEYS = ["shops", "downtime", "sessions", "stats", "graveyard", "multiclassing", "goals"]


def owned_club(plan, slug):
    owner = User.objects.create_user(f"{slug}@example.com", password="pw", plan=plan)
    return Club.objects.create(name=f"Club {slug}", slug=slug, owner=owner)


def member_client(login, club, admin=False):
    user = User.objects.create_user(f"m-{club.slug}@example.com", password="pw")
    Membership.objects.create(user=user, club=club, is_club_admin=admin)
    return login(user)


@pytest.mark.parametrize("name", LOCKED_URLS)
def test_free_club_shows_needs_plus(login, name):
    club = owned_club(plans.FREE, "free")
    response = member_client(login, club).get(reverse(name, args=[club.slug]))
    body = response.content.decode()
    assert response.status_code == 404
    assert "needs the Plus plan" in body
    assert "turned off by" not in body
    assert reverse("plans") in body


@pytest.mark.parametrize("name", LOCKED_URLS)
def test_plus_club_is_open(login, name):
    club = owned_club(plans.PLUS, "plus")
    response = member_client(login, club).get(reverse(name, args=[club.slug]))
    assert response.status_code == 200


def test_free_nav_hides_locked_features(login):
    club = owned_club(plans.FREE, "free")
    body = member_client(login, club).get(reverse("club_home", args=[club.slug])).content.decode()
    for name in LOCKED_URLS:
        assert reverse(name, args=[club.slug]) not in body


def test_free_keeps_open_features():
    club = owned_club(plans.FREE, "free")
    for key in OPEN_KEYS:
        assert feature_enabled(club, key)
        assert not feature_locked_by_plan(club, key)
    for key in ("quests", "map", "pets", "newsletter"):
        assert not feature_enabled(club, key)


@pytest.mark.parametrize("stored_on", [True, False])
def test_settings_locked_switch_keeps_value(login, stored_on):
    club = owned_club(plans.FREE, "free")
    if not stored_on:
        set_feature(club, "quests", False)
    before = list(club.disabled_features)
    client = member_client(login, club, admin=True)
    url = reverse("accounts:club_settings", args=[club.slug])
    page = client.get(url).content.decode()
    assert "Needs Plus" in page
    base = {"form": "features"}
    for extra in ({}, {"feature_quests": "on"}):
        client.post(url, {**base, **extra})
        club.refresh_from_db()
        assert club.disabled_features == before
    club.owner.plan = plans.PLUS
    club.owner.save()
    club = Club.objects.get(pk=club.pk)
    assert feature_enabled(club, "quests") is stored_on


def test_clubs_with_feature_skips_free_and_archived():
    plus = owned_club(plans.PLUS, "plus")
    owned_club(plans.FREE, "free")
    archived = owned_club(plans.PLUS, "gone")
    archived.archived_at = timezone.now()
    archived.save()
    assert clubs_with_feature("newsletter") == [plus]


def test_sandbox_club_has_everything():
    club = owned_club(plans.FREE, "sb")
    DemoSandbox.objects.create(club=club, visitor=club.owner, slot=1)
    for key in ("quests", "map", "pets", "newsletter"):
        assert not feature_locked_by_plan(club, key)
        assert feature_enabled(club, key)
