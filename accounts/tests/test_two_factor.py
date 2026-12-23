"""Site admin two-factor sign-in (U401)."""

import pytest
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

pytestmark = [pytest.mark.story("U401"), pytest.mark.django_db]

ON = override_settings(TWO_FACTOR_REQUIRED=True, OTP_TOTP_THROTTLE_FACTOR=0)
LOCMEM = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "two-factor-tests",
    }
}


def code(device):
    return f"{totp(device.bin_key, device.step, device.t0, device.digits, device.drift):06d}"


def wrong(device):
    return f"{(int(code(device)) + 1) % 1000000:06d}"


def device_for(user, confirmed=True):
    return TOTPDevice.objects.create(user=user, name="app", confirmed=confirmed)


@pytest.fixture
def admin_client(site_admin):
    c = Client()
    c.force_login(site_admin)
    return c


def test_gate_off_in_tests(admin_client):
    assert admin_client.get(reverse("site_clubs")).status_code == 200


@ON
def test_no_device_redirects_to_setup_with_next(admin_client):
    r = admin_client.get(reverse("site_clubs"))
    assert r.status_code == 302
    assert r.url.startswith(reverse("two_factor_setup"))
    assert "next=" in r.url


@ON
def test_setup_shows_qr_and_stable_secret(admin_client, site_admin):
    r1 = admin_client.get(reverse("two_factor_setup"))
    assert b"<svg" in r1.content
    secret = r1.context["secret"]
    assert secret in r1.content.decode()
    assert admin_client.get(reverse("two_factor_setup")).context["secret"] == secret


@ON
def test_setup_wrong_then_right_code(admin_client, site_admin):
    url = reverse("two_factor_setup")
    admin_client.get(url)
    d = TOTPDevice.objects.get(user=site_admin)
    r = admin_client.post(url, {"token": wrong(d)})
    assert r.status_code == 200
    d.refresh_from_db()
    assert not d.confirmed
    d.throttle_reset()
    r = admin_client.post(url, {"token": code(d), "next": reverse("site_clubs")})
    assert r.status_code == 200
    assert r.context["next_url"] == reverse("site_clubs")
    d.refresh_from_db()
    assert d.confirmed
    assert admin_client.get(reverse("site_clubs")).status_code == 200


@ON
def test_device_redirects_to_verify_and_wrong_code_refused(admin_client, site_admin):
    d = device_for(site_admin)
    r = admin_client.get(reverse("site_clubs"))
    assert r.url.startswith(reverse("two_factor_verify"))
    r = admin_client.post(reverse("two_factor_verify"), {"token": wrong(d)})
    assert r.status_code == 200
    assert admin_client.get(reverse("site_clubs")).status_code == 302


@ON
def test_right_code_opens_pages_and_new_session_asks_again(admin_client, site_admin):
    d = device_for(site_admin)
    r = admin_client.post(reverse("two_factor_verify"), {"token": code(d)})
    assert r.status_code == 302
    assert admin_client.get(reverse("site_clubs")).status_code == 200
    other = Client()
    other.force_login(site_admin)
    assert other.get(reverse("site_clubs")).status_code == 302


@ON
def test_verify_page_input_attributes(admin_client, site_admin):
    device_for(site_admin)
    html = admin_client.get(reverse("two_factor_verify")).content.decode()
    assert 'autocomplete="one-time-code"' in html
    assert 'inputmode="numeric"' in html


@ON
@override_settings(CACHES=LOCMEM)
def test_sixth_try_is_refused(admin_client, site_admin, django_user_model):
    cache.clear()
    d = device_for(site_admin)
    url = reverse("two_factor_verify")
    for _ in range(5):
        assert admin_client.post(url, {"token": wrong(d)}).status_code == 200
    assert admin_client.post(url, {"token": code(d)}).status_code == 429
    other = django_user_model.objects.create_superuser("b@example.com", password="pw")
    d2 = device_for(other)
    c2 = Client()
    c2.force_login(other)
    assert c2.post(url, {"token": code(d2)}).status_code == 302
    cache.clear()


@ON
def test_other_roles_are_not_gated(club, club_admin, game_master, player):
    for user in (club_admin, game_master, player):
        c = Client()
        c.force_login(user)
        r = c.get(reverse("home"))
        assert not (r.status_code == 302 and "two-factor" in r.url)


@ON
def test_login_ends_at_setup_and_logout_works(site_admin):
    c = Client()
    r = c.post(reverse("login"), {"username": site_admin.email, "password": "pw"}, follow=True)
    assert r.redirect_chain[-1][0].startswith(reverse("two_factor_setup"))
    assert c.post(reverse("logout")).status_code in (200, 302)
    assert "two-factor" not in c.get(reverse("site_clubs")).url


@ON
def test_must_change_password_comes_first(admin_client, site_admin):
    site_admin.must_change_password = True
    site_admin.save()
    r = admin_client.get(reverse("site_clubs"))
    assert r.url == reverse("password_change")


@pytest.fixture
def staff_user(db):
    from accounts.models import User

    return User.objects.create_user(
        "staff@example.com", password="pw", display_name="Staff", is_staff=True
    )


@ON
@pytest.mark.story("U956")
def test_staff_without_device_goes_to_setup(staff_user):
    c = Client()
    c.force_login(staff_user)
    r = c.get(reverse("home"))
    assert r.status_code == 302
    assert r.url.startswith(reverse("two_factor_setup"))
    assert "next=" in r.url
    assert c.get(reverse("two_factor_setup")).status_code == 200


@ON
@pytest.mark.story("U956")
def test_staff_with_device_must_verify(staff_user):
    device = device_for(staff_user)
    c = Client()
    c.force_login(staff_user)
    r = c.get(reverse("home"))
    assert r.status_code == 302
    assert r.url.startswith(reverse("two_factor_verify"))
    c.post(reverse("two_factor_verify"), {"token": code(device)})
    r = c.get(reverse("home"))
    assert not (r.status_code == 302 and "two-factor" in r.url)
