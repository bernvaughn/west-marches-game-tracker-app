from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django_otp import login as otp_login

from .. import two_factor as tf
from ..ratelimit import rate_limit

_limited = rate_limit(
    tf.RATE_PREFIX,
    tf.VERIFY_LIMIT,
    tf.VERIFY_WINDOW,
    key_func=lambda r: str(r.user.pk),
    count_methods=("POST",),
    html_429=True,
)


def _guard(view):
    return login_required(_limited(view))


def _next_context(request):
    return request.POST.get("next") or request.GET.get("next") or ""


@_guard
def setup(request):
    user = request.user
    if not user.is_superuser:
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
            return redirect(tf.safe_next(request))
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
    if not user.is_superuser:
        raise Http404
    device = tf.confirmed_totp(user)
    if device is None:
        return redirect(
            f"{reverse('two_factor_setup')}?{urlencode({'next': _next_context(request)})}"
        )
    form = tf.TokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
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
        {"form": form, "next": _next_context(request)},
    )
