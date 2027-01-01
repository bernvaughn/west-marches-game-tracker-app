import pytest
from django.urls import reverse

from accounts.models import JoinRequest, Membership

pytestmark = pytest.mark.django_db


@pytest.mark.story("U2460")
def test_one_club_home_redirects_to_club(login, player):
    resp = login(player).get("/")
    assert resp.status_code == 302
    assert resp.url == "/c/club-a/"


@pytest.mark.story("U2460")
def test_two_clubs_see_the_list(login, player, other_club):
    Membership.objects.create(user=player, club=other_club)
    resp = login(player).get("/")
    assert resp.status_code == 200
    assert "Your clubs" in resp.content.decode()


@pytest.mark.story("U2460")
def test_one_club_with_waiting_request_sees_the_list(login, player, other_club):
    JoinRequest.objects.create(
        user=player,
        club=other_club,
        source=JoinRequest.Source.LINK,
        status=JoinRequest.Status.PENDING,
    )
    resp = login(player).get("/")
    assert resp.status_code == 200


@pytest.mark.story("U2460")
def test_your_clubs_shows_list_for_one_club_without_redirect(login, player):
    resp = login(player).get(reverse("your_clubs"))
    assert resp.status_code == 200
    assert "Open club" in resp.content.decode()


@pytest.mark.story("U2460")
def test_your_clubs_needs_sign_in(client):
    resp = client.get(reverse("your_clubs"))
    assert resp.status_code == 302
    assert "/login" in resp.url or "login" in resp.url


@pytest.mark.story("U2460")
def test_menu_entry_points_to_your_clubs(login, player):
    resp = login(player).get(reverse("your_clubs"))
    assert 'href="/clubs/"' in resp.content.decode()
