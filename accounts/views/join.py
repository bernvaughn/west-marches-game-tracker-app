"""Join a club through an invite link. Story U556."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.cache import patch_cache_control, patch_vary_headers

from accounts.ratelimit import get_client_ip, rate_limit

from .. import invites
from ..forms.join import JoinSignUpForm
from ..models import JoinRequest, Membership


def _client_ip_key(request, **kwargs):
    """Rate-limit key: the client IP. Route arguments (e.g. the token) are ignored."""
    return get_client_ip(request)


def _no_shared_cache(response):
    """Keep a shared cache from storing a page that depends on the cookie."""
    patch_cache_control(response, private=True, no_store=True)
    patch_vary_headers(response, ["Cookie"])
    return response


@rate_limit(
    prefix="join",
    limit=lambda: settings.RATELIMIT_JOIN_ATTEMPTS,
    window=lambda: settings.RATELIMIT_JOIN_WINDOW,
    key_func=_client_ip_key,
    count_methods=("POST",),
    html_429=True,
)
def join(request, token):
    """Show the join page for a live link; record a join request on POST."""
    link = invites.live_link(token)
    if link is None:
        return render(request, "accounts/invites/join.html", {"dead": True}, status=404)

    club = link.club
    member_count = Membership.objects.current().filter(club=club).count()
    is_member = False
    pending = None
    if request.user.is_authenticated:
        is_member = Membership.objects.current().filter(club=club, user=request.user).exists()
        pending = JoinRequest.objects.filter(
            club=club, user=request.user, status=JoinRequest.Status.PENDING
        ).first()

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        try:
            invites.request_to_join(link, request.user)
        except invites.InviteError as err:
            messages.error(request, err.message)
        return redirect("join", token=token)

    if not request.user.is_authenticated:
        state = "signed_out"
    elif is_member:
        state = "member"
    elif pending is not None and pending.source == JoinRequest.Source.LINK:
        state = "waiting"
    elif pending is not None:
        state = "offer"
    else:
        state = "ask"

    response = render(
        request,
        "accounts/invites/join.html",
        {
            "club": club,
            "link": link,
            "member_count": member_count,
            "dead": False,
            "state": state,
        },
    )
    return _no_shared_cache(response)


@rate_limit(
    prefix="join_signup",
    limit=lambda: settings.RATELIMIT_SIGNUP_ATTEMPTS,
    window=lambda: settings.RATELIMIT_SIGNUP_WINDOW,
    key_func=_client_ip_key,
    count_methods=("POST",),
    html_429=True,
)
def join_new_account(request, token):
    """Sign up from an invite link, then ask to join."""
    link = invites.live_link(token)
    if link is None:
        return render(request, "accounts/invites/join.html", {"dead": True}, status=404)

    club = link.club
    if request.user.is_authenticated:
        return redirect("join", token=token)

    if request.method == "POST":
        form = JoinSignUpForm(request.POST)
        if form.is_valid():
            user = None
            with transaction.atomic():
                user = form.save()
                if user is not None:
                    invites.request_to_join(link, user)
            if user is None:
                return render(
                    request,
                    "accounts/invites/join_new_account.html",
                    {"club": club, "link": link, "form": form},
                )
            auth_login(request, user)
            return redirect("join", token=token)
    else:
        form = JoinSignUpForm()

    response = render(
        request,
        "accounts/invites/join_new_account.html",
        {"club": club, "link": link, "form": form},
    )
    return _no_shared_cache(response)
