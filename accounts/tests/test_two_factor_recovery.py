"""Recovery codes for site admins (U402)."""

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, override_settings
from django.urls import reverse
from django_otp.oath import totp
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

pytestmark = [pytest.mark.story("U402"), pytest.mark.django_db]

ON = override_settings(
    TWO_FACTOR_REQUIRED=True, OTP_TOTP_THROTTLE_FACTOR=0, OTP_STATIC_THROTTLE_FACTOR=0
)


def code(device):
    return f"{totp(device.bin_key, device.step, device.t0, device.digits, device.drift):06d}"


def device_for(user, confirmed=True):
    return TOTPDevice.objects.create(user=user, name="app", confirmed=confirmed)


@pytest.fixture
def admin_client(site_admin):
    c = Client()
    c.force_login(site_admin)
    return c


def _setup_codes(client, user):
    """Run set-up and return the codes shown."""
    dev = TOTPDevice.objects.create(user=user, name="app", confirmed=False)
    r = client.post(reverse("two_factor_setup"), {"token": code(dev)})
    return r, dev


@ON
def test_setup_shows_ten_codes_once(admin_client, site_admin):
    r, _ = _setup_codes(admin_client, site_admin)
    assert r.status_code == 200
    codes = r.context["codes"]
    assert len(codes) == 10
    assert set(codes) == set(StaticToken.objects.values_list("token", flat=True))
    assert "no-store" in r["Cache-Control"]
    r2 = admin_client.get(reverse("two_factor_setup"))
    assert not any(c.encode() in r2.content for c in codes)


@ON
def test_recovery_code_signs_in_once(admin_client, site_admin):
    r, _ = _setup_codes(admin_client, site_admin)
    shown = r.context["codes"][0]
    fresh = Client()
    fresh.force_login(site_admin)
    assert fresh.get(reverse("site_clubs")).status_code == 302
    url = reverse("two_factor_verify") + "?next=/site/clubs/"
    typed = f" {shown[:4].upper()} {shown[4:].upper()}"
    r = fresh.post(url, {"recovery_code": typed, "next": "/site/clubs/"})
    assert r.status_code == 302 and r.url == "/site/clubs/"
    assert fresh.get(reverse("site_clubs")).status_code == 200
    assert not StaticToken.objects.filter(token=shown).exists()
    again = Client()
    again.force_login(site_admin)
    r = again.post(url, {"recovery_code": shown})
    assert r.status_code == 200
    assert b"did not work" in r.content
    assert again.get(reverse("site_clubs")).status_code == 302


@ON
def test_new_codes_replace_old(admin_client, site_admin):
    r, dev = _setup_codes(admin_client, site_admin)
    old = r.context["codes"]
    url = reverse("two_factor_new_codes")
    bad = admin_client.post(url, {"token": "000000"})
    assert bad.status_code == 200
    assert set(StaticToken.objects.values_list("token", flat=True)) == set(old)
    TOTPDevice.objects.filter(pk=dev.pk).update(last_t=-1)
    dev.refresh_from_db()
    good = admin_client.post(url, {"token": code(dev)})
    assert good.status_code == 200
    new = good.context["codes"]
    assert len(new) == 10 and not set(new) & set(old)
    assert "no-store" in good["Cache-Control"]
    assert admin_client.get(reverse("site_clubs")).status_code == 200
    for c in old:
        other = Client()
        other.force_login(site_admin)
        assert other.post(reverse("two_factor_verify"), {"recovery_code": c}).status_code == 200
        assert other.get(reverse("site_clubs")).status_code == 302


@ON
def test_new_codes_access(club_admin, site_admin):
    c = Client()
    c.force_login(club_admin)
    assert c.get(reverse("two_factor_new_codes")).status_code == 404
    device_for(site_admin)
    a = Client()
    a.force_login(site_admin)
    r = a.get(reverse("two_factor_new_codes"))
    assert r.status_code == 302 and r.url.startswith(reverse("two_factor_verify"))


def test_reset_command_removes_devices(site_admin):
    device_for(site_admin)
    StaticDevice.objects.create(user=site_admin, name="r", confirmed=True)
    call_command("reset_two_factor", site_admin.email.upper())
    assert not TOTPDevice.objects.filter(user=site_admin).exists()
    assert not StaticDevice.objects.filter(user=site_admin).exists()
    with pytest.raises(CommandError):
        call_command("reset_two_factor", "nobody@example.com")


@ON
def test_reset_sends_signed_in_admin_to_setup(admin_client, site_admin):
    _setup_codes(admin_client, site_admin)
    assert admin_client.get(reverse("site_clubs")).status_code == 200
    call_command("reset_two_factor", site_admin.email)
    r = admin_client.get(reverse("site_clubs"))
    assert r.status_code == 302 and r.url.startswith(reverse("two_factor_setup"))


@ON
def test_static_only_user_goes_to_setup(admin_client, site_admin):
    StaticDevice.objects.create(user=site_admin, name="r", confirmed=True)
    r = admin_client.get(reverse("site_clubs"))
    assert r.status_code == 302 and r.url.startswith(reverse("two_factor_setup"))
