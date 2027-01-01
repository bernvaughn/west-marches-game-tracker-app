from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import JoinRequest, Membership

pytestmark = pytest.mark.story("FOUNDATION")


def test_login_with_email(client, club, player):
    resp = client.post(reverse("login"), {"username": "player@example.com", "password": "pw"})
    assert resp.status_code == 302
    assert resp["Location"] == reverse("club_home", args=[club.slug])
    assert client.get(reverse("your_clubs")).status_code == 200


def test_login_with_mixed_case_email(client, club, player):
    resp = client.post(reverse("login"), {"username": "Player@Example.COM", "password": "pw"})
    assert resp.status_code == 302
    assert resp["Location"] == reverse("club_home", args=[club.slug])
    assert client.get(reverse("your_clubs")).status_code == 200


def test_login_with_uppercase_email(client, club, player):
    resp = client.post(reverse("login"), {"username": "PLAYER@EXAMPLE.COM", "password": "pw"})
    assert resp.status_code == 302
    assert resp["Location"] == reverse("club_home", args=[club.slug])


def test_login_bad_password(client, club, player):
    resp = client.post(reverse("login"), {"username": "player@example.com", "password": "x"})
    assert resp.status_code == 200


def test_logout_post(login, player):
    client = login(player)
    assert client.get(reverse("logout")).status_code == 405
    resp = client.post(reverse("logout"))
    assert resp.status_code == 200
    assert b"signed out" in resp.content.lower()
    resp = client.get(reverse("home"))
    assert "public/landing.html" in [t.name for t in resp.templates]


def test_home_lists_only_own_clubs(login, player, club, other_club):
    body = login(player).get(reverse("your_clubs")).content.decode()
    assert club.name in body
    assert other_club.name not in body


def test_home_lists_all_clubs_for_site_admin(login, site_admin, club, other_club):
    body = login(site_admin).get(reverse("home")).content.decode()
    assert club.name in body and other_club.name in body


@pytest.mark.django_db
def test_home_shows_landing_to_anonymous_visitor(client):
    resp = client.get(reverse("home"))
    assert resp.status_code == 200
    assert "public/landing.html" in [t.name for t in resp.templates]


def _post_login(client, **extra):
    return client.post(
        reverse("login"), {"username": "player@example.com", "password": "pw", **extra}
    )


@pytest.mark.story("U1050")
def test_login_two_clubs_shows_picker(client, club, other_club, player):
    Membership.objects.create(user=player, club=other_club)
    assert _post_login(client)["Location"] == reverse("home")


@pytest.mark.story("U1050")
def test_login_safe_next_wins(client, club, player):
    resp = _post_login(client, next="/clubs/")
    assert resp["Location"] == "/clubs/"


@pytest.mark.story("U1050")
def test_login_archived_second_club_counts_as_one(client, club, other_club, player):
    Membership.objects.create(user=player, club=other_club)
    other_club.archived_at = timezone.now()
    other_club.save()
    assert _post_login(client)["Location"] == reverse("club_home", args=[club.slug])


@pytest.mark.story("U1050")
def test_login_pending_invitation_keeps_picker(client, club, other_club, player):
    JoinRequest.objects.create(
        user=player,
        club=other_club,
        source=JoinRequest.Source.EMAIL,
        status=JoinRequest.Status.PENDING,
        expires_at=timezone.now() + timedelta(days=3),
    )
    assert _post_login(client)["Location"] == reverse("home")


@pytest.mark.story("U1050")
def test_login_site_admin_with_one_membership_goes_to_club(client, club, site_admin):
    Membership.objects.create(user=site_admin, club=club)
    resp = client.post(reverse("login"), {"username": "site@example.com", "password": "pw"})
    assert resp["Location"] == reverse("club_home", args=[club.slug])
