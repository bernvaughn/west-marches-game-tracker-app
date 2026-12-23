from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.utils.http import urlencode
from django_otp import login as otp_login
from django_otp.plugins.otp_static.models import StaticDevice

from .. import two_factor as tf
from ..ratelimit import rate_limit

_limited = rate_limit(
    tf.RATE_PREFIX,
    tf.VERIFY_LIMIT,
    tf.VERIFY_WINDOW,
    key_func=lambda r: str(r.user.pk),
    count_methods=("POST",),
    html_429=True,
    lockout=True,
)


def _guard(view):
    return login_required(_limited(view))


def _next_context(request):
    return request.POST.get("next") or request.GET.get("next") or ""


def _show_codes(request, codes, next_url):
    response = render(
        request,
        "accounts/two_factor/recovery_codes.html",
        {"codes": codes, "next_url": next_url},
    )
    add_never_cache_headers(response)
    return response


@_guard
def setup(request):
    user = request.user
    if not tf.second_step_account(user):
        raise Http404
    if tf.has_confirmed_device(user):
        return redirect(
            f"{reverse('two_factor_verify')}?{urlencode({'next': _next_context(request)})}"
        )
    device = tf.get_or_create_pending_totp(user)
    form = tf.TokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if device.verify_is_allowed()[0] and device.verify_token(form.cleaned_data["token"]):
            device.confirmed = True
            device.save()
            otp_login(request, device)
            return _show_codes(request, tf.make_recovery_codes(user), tf.safe_next(request))
        form.add_error("token", "That code did not match. Try the newest code in your app.")
    return render(
        request,
        "accounts/two_factor/setup.html",
        {
            "form": form,
            "qr_svg": tf.qr_svg(device),
            "secret": tf.secret_text(device),
            "next": _next_context(request),
        },
    )


@_guard
def verify(request):
    user = request.user
    if not tf.second_step_account(user):
        raise Http404
    device = tf.confirmed_totp(user)
    if device is None:
        return redirect(
            f"{reverse('two_factor_setup')}?{urlencode({'next': _next_context(request)})}"
        )
    form = tf.TokenForm()
    recovery_form = tf.RecoveryCodeForm()
    if request.method == "POST" and "recovery_code" in request.POST:
        recovery_form = tf.RecoveryCodeForm(request.POST)
        if recovery_form.is_valid():
            static = StaticDevice.objects.filter(user=user).first()
            code = recovery_form.cleaned_data["recovery_code"]
            if static is not None and static.verify_token(code):
                otp_login(request, static)
                left = static.token_set.count()
                messages.warning(
                    request,
                    f"You used a recovery code. You have {left} left. "
                    "Make new codes on the Site settings page.",
                )
                return redirect(tf.safe_next(request))
            recovery_form.add_error(
                "recovery_code", "That recovery code did not work. Each code works once."
            )
    elif request.method == "POST":
        form = tf.TokenForm(request.POST)
        if form.is_valid():
            if not device.verify_is_allowed()[0]:
                form.add_error("token", "Wait a few seconds and try again.")
            elif device.verify_token(form.cleaned_data["token"]):
                otp_login(request, device)
                return redirect(tf.safe_next(request))
            else:
                form.add_error("token", "That code did not match. Try the newest code in your app.")
    return render(
        request,
        "accounts/two_factor/verify.html",
        {
            "form": form,
            "recovery_form": recovery_form,
            "recovery_open": recovery_form.is_bound,
            "next": _next_context(request),
        },
    )


@_guard
def new_codes(request):
    user = request.user
    if not tf.second_step_account(user):
        raise Http404
    device = tf.confirmed_totp(user)
    if device is None:
        return redirect(reverse("two_factor_setup"))
    form = tf.TokenForm()
    if request.method == "POST":
        form = tf.TokenForm(request.POST)
        if form.is_valid():
            if not device.verify_is_allowed()[0]:
                form.add_error("token", "Wait a few seconds and try again.")
            elif device.verify_token(form.cleaned_data["token"]):
                otp_login(request, device)
                return _show_codes(request, tf.make_recovery_codes(user), reverse("site_settings"))
            else:
                form.add_error("token", "That code did not match. Try the newest code in your app.")
    return render(request, "accounts/two_factor/recovery_codes.html", {"form": form})
