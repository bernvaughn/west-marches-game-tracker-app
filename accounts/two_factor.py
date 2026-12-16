"""Second sign-in step for site admins (superusers): an authenticator app code.

`django_otp` keeps the devices and marks a session verified. This module holds the gate,
the shared helpers and the token form. The recovery-code work extends these helpers.
"""

import base64

import segno
from django import forms
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.safestring import mark_safe
from django_otp import devices_for_user
from django_otp.plugins.otp_totp.models import TOTPDevice

VERIFY_LIMIT = 5
VERIFY_WINDOW = 15 * 60
RATE_PREFIX = "two_factor"


def gate_applies(user):
    """True when this user must hold an OTP-verified session."""
    return bool(
        getattr(settings, "TWO_FACTOR_REQUIRED", True)
        and user.is_authenticated
        and user.is_superuser
        and not user.must_change_password
    )


def confirmed_totp(user):
    return TOTPDevice.objects.filter(user=user, confirmed=True).first()


def has_confirmed_device(user):
    return any(True for _ in devices_for_user(user, confirmed=True))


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
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return reverse(default)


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
