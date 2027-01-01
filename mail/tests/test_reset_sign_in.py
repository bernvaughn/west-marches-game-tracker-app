import pytest
from django.test import override_settings
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.models import Membership
from mail.tokens import issue

pytestmark = pytest.mark.django_db

STRONG = "Tr0ub4dor&3-horse-staple"


def _post(client, token):
    url = reverse("mail_public:reset_password", args=[token])
    return client.post(url, {"password": STRONG, "confirm": STRONG})


@pytest.mark.story("U249701")
def test_reset_signs_in_and_opens_club(client, club, player):
    resp = _post(client, issue("password_reset", player))
    assert resp.status_code == 302
    assert resp.url == reverse("club_home", args=[club.slug])
    assert client.session["_auth_user_id"] == str(player.pk)
    assert client.get(resp.url, follow=True).status_code == 200


@pytest.mark.story("U249701")
def test_response_sets_known_device_cookie(client, club, player):
    resp = _post(client, issue("password_reset", player))
    assert resp.cookies["known_device"].value


@pytest.mark.story("U249702")
@override_settings(TWO_FACTOR_REQUIRED=True)
def test_site_admin_without_device_meets_setup(client, club, site_admin):
    Membership.objects.create(user=site_admin, club=club)
    resp = _post(client, issue("password_reset", site_admin))
    resp = client.get(resp.url)
    assert resp.status_code == 302
    assert resp.url.startswith(reverse("two_factor_setup"))


@pytest.mark.story("U249702")
@override_settings(TWO_FACTOR_REQUIRED=True)
def test_site_admin_with_device_meets_verify(client, club, site_admin):
    Membership.objects.create(user=site_admin, club=club)
    TOTPDevice.objects.create(user=site_admin, name="app", confirmed=True)
    resp = _post(client, issue("password_reset", site_admin))
    resp = client.get(resp.url)
    assert resp.status_code == 302
    assert resp.url.startswith(reverse("two_factor_verify"))


@pytest.mark.story("U249701")
def test_other_sessions_end(client, login, club, player):
    other = login(player)
    assert "_auth_user_id" in other.session
    _post(client, issue("password_reset", player))
    assert "_auth_user_id" not in other.session


@pytest.mark.story("U249701")
def test_link_works_once(client, club, player):
    token = issue("password_reset", player)
    _post(client, token)
    client.logout()
    resp = _post(client, token)
    assert resp.status_code == 200
    assert b"Invalid or expired link" in resp.content
    assert "_auth_user_id" not in client.session


@pytest.mark.story("U249701")
def test_deactivated_account_is_not_signed_in(client, club, player):
    token = issue("password_reset", player)
    player.is_active = False
    player.save()
    resp = _post(client, token)
    assert resp.status_code == 302
    assert resp.url == reverse("login")
    assert "_auth_user_id" not in client.session
    assert "known_device" not in resp.cookies
