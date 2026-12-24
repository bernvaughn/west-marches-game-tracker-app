import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.models import Membership
from mail.tokens import issue

pytestmark = pytest.mark.django_db

STRONG = "Tr0ub4dor&3-horse-staple"


def _post(client, token):
    url = reverse("mail_public:welcome_set_password", args=[token])
    return client.post(url, {"password": STRONG, "confirm": STRONG})


@pytest.mark.story("U1370")
def test_post_signs_in_and_goes_to_club_home(client, club, player):
    resp = _post(client, issue("welcome", player, club=club))
    assert resp.status_code == 302
    assert resp.url == reverse("club_home", args=[club.slug])
    assert client.session["_auth_user_id"] == str(player.pk)
    assert client.get(resp.url, follow=True).status_code == 200


@pytest.mark.story("U1370")
def test_link_without_membership_goes_to_usual_page(client, other_club, player):
    resp = _post(client, issue("welcome", player, club=other_club))
    assert resp.status_code == 302
    assert resp.url != reverse("club_home", args=[other_club.slug])
    assert client.session["_auth_user_id"] == str(player.pk)


@pytest.mark.story("U1370")
def test_link_without_club_goes_to_usual_page(client, player):
    resp = _post(client, issue("welcome", player))
    assert resp.status_code == 302
    assert client.session["_auth_user_id"] == str(player.pk)


@pytest.mark.story("U1370")
def test_response_sets_known_device_cookie(client, club, player):
    resp = _post(client, issue("welcome", player, club=club))
    cookie = resp.cookies["known_device"]
    assert cookie.value
    assert cookie["path"] == reverse("login")


@pytest.mark.story("U1370")
def test_other_sessions_end(client, login, club, player):
    other = login(player)
    assert "_auth_user_id" in other.session
    _post(client, issue("welcome", player, club=club))
    assert "_auth_user_id" not in other.session


@pytest.mark.story("U1371")
@override_settings(TWO_FACTOR_REQUIRED=True)
def test_site_admin_meets_two_factor(client, club, site_admin):
    Membership.objects.create(user=site_admin, club=club)
    resp = _post(client, issue("welcome", site_admin, club=club))
    assert resp.status_code == 302
    resp = client.get(resp.url)
    assert resp.status_code == 302
    assert resp.url.startswith(reverse("two_factor_setup"))


@pytest.mark.story("U1372")
def test_deactivated_account_is_not_signed_in(client, login, club, player):
    other = login(player)
    token = issue("welcome", player, club=club)
    player.is_active = False
    player.save()
    resp = _post(client, token)
    assert resp.status_code == 302
    assert resp.url == reverse("login")
    assert "_auth_user_id" not in client.session
    assert "known_device" not in resp.cookies
    assert "_auth_user_id" not in other.session
    player.refresh_from_db()
    assert player.check_password(STRONG)
