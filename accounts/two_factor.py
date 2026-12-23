"""Second sign-in step for site admins and staff accounts: an authenticator app code.

`django_otp` keeps the devices and marks a session verified. This module holds the gate,
the shared helpers and the token form. The recovery-code work extends these helpers.
"""

import base64

import segno
from django import forms
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.safestring import mark_safe
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.redirects import safe_next_url

VERIFY_LIMIT = 5
VERIFY_WINDOW = 15 * 60
RATE_PREFIX = "two_factor"
RECOVERY_CODE_COUNT = 10


def second_step_account(user):
    """True for the accounts that the admin site admits: site admins and staff."""
    return bool(user.is_superuser or user.is_staff)


def gate_applies(user):
    """True when this user must hold an OTP-verified session."""
    return bool(
        getattr(settings, "TWO_FACTOR_REQUIRED", True)
        and user.is_authenticated
        and second_step_account(user)
        and not user.must_change_password
    )


def confirmed_totp(user):
    return TOTPDevice.objects.filter(user=user, confirmed=True).first()


def has_confirmed_device(user):
    """Only a confirmed app counts. A recovery-code device alone would loop set-up and verify."""
    return confirmed_totp(user) is not None


def make_recovery_codes(user):
    """Replace the user's recovery codes with new ones. Return the plain codes."""
    with transaction.atomic():
        devices = list(StaticDevice.objects.filter(user=user).order_by("pk"))
        if devices:
            device = devices[0]
            for extra in devices[1:]:
                extra.delete()
        else:
            device = StaticDevice.objects.create(user=user, name="Recovery codes", confirmed=True)
        device.token_set.all().delete()
        codes = [StaticToken.random_token() for _ in range(RECOVERY_CODE_COUNT)]
        StaticToken.objects.bulk_create([StaticToken(device=device, token=c) for c in codes])
    return codes


def normalize_recovery_code(value):
    return "".join(value.split()).replace("-", "").lower()


def get_or_create_pending_totp(user):
    """Reuse the unconfirmed device so a reload keeps the same secret."""
    device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None:
        device = TOTPDevice.objects.create(user=user, name="Authenticator app", confirmed=False)
    return device


def qr_svg(device):
    """Inline SVG of the set-up QR code. The input is generated, not typed by a person."""
    svg = segno.make(device.config_url).svg_inline(scale=5, dark="#000", light="#fff", border=2)
    return mark_safe(svg)  # noqa: S308


def secret_text(device):
    raw = base64.b32encode(device.bin_key).decode().rstrip("=")
    return " ".join(raw[i : i + 4] for i in range(0, len(raw), 4))


def safe_next(request, default="home"):
    target = request.POST.get("next") or request.GET.get("next")
    return safe_next_url(request, target) or reverse(default)


class TokenForm(forms.Form):
    token = forms.CharField(
        label="Code from your app",
        max_length=12,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "one-time-code",
                "inputmode": "numeric",
                "autofocus": True,
                "pattern": "[0-9 ]*",
            }
        ),
    )

    def clean_token(self):
        return "".join(self.cleaned_data["token"].split())


class RecoveryCodeForm(forms.Form):
    recovery_code = forms.CharField(
        label="Recovery code",
        max_length=20,
        widget=forms.TextInput(
            attrs={"autocomplete": "off", "autocapitalize": "none", "spellcheck": "false"}
        ),
    )

    def clean_recovery_code(self):
        return normalize_recovery_code(self.cleaned_data["recovery_code"])


class TwoFactorMiddleware:
    """Send a signed-in site admin without a verified session to set-up or verify."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if gate_applies(user) and not user.is_verified():
            allowed = {reverse(n) for n in ("two_factor_setup", "two_factor_verify", "logout")}
            static_prefix = "/" + settings.STATIC_URL.lstrip("/")
            if request.path not in allowed and not request.path.startswith(static_prefix):
                name = "two_factor_verify" if has_confirmed_device(user) else "two_factor_setup"
                url = f"{reverse(name)}?{urlencode({'next': request.get_full_path()})}"
                if request.headers.get("HX-Request") == "true":
                    response = HttpResponse(status=204)
                    response["HX-Redirect"] = url
                    return response
                return redirect(url)
        return self.get_response(request)
