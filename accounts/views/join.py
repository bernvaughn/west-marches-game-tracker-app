"""Join a club through an invite link. Story U556."""

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.ratelimit import client_limit_key, rate_limit
from mail import tokens

from .. import invites
from ..forms.join import JoinSignUpForm
from ..join_confirm import (
    PURPOSE,
    SEND_FAILED,
    confirm,
    email_approved,
    send_confirm,
    send_existing_notice,
    send_failed,
)
from ..models import JoinRequest, Membership

logger = logging.getLogger(__name__)


def _client_ip_key(request, **kwargs):
    """Rate-limit key: the client IP. Route arguments (e.g. the token) are ignored."""
    return client_limit_key(request)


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
        else:
            if request.user.email_unconfirmed_since is None:
                approved = invites.auto_approve(request.user, club)
                if approved is not None:
                    email_approved(request, approved)
                    messages.success(request, f"You joined {club.name} as a player.")
                    return redirect("club_home", club.slug)
        return redirect("join", token=token)

    if not request.user.is_authenticated:
        state = "signed_out"
    elif is_member:
        state = "member"
    elif (
        pending is not None
        and pending.source == JoinRequest.Source.LINK
        and request.user.email_unconfirmed_since is not None
    ):
        state = "confirm"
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
            "join_club": club,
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
            with transaction.atomic():
                user = form.save()
                if user is not None:
                    invites.request_to_join(link, user)
            if user is not None:
                result = send_confirm(request, user, link)
                if send_failed(result):
                    logger.warning("Join confirm email for user %s was not sent", user.pk)
            elif form.existing_user is not None:
                send_existing_notice(request, form.existing_user, link)
            request.session["join_check_email"] = form.cleaned_data["email"]
            return redirect("join_check_email", token=token)
    else:
        form = JoinSignUpForm()

    response = render(
        request,
        "accounts/invites/join_new_account.html",
        {"join_club": club, "link": link, "form": form},
    )
    return _no_shared_cache(response)


@require_GET
def join_check_email(request, token):
    """Tell a visitor to open the email we sent. Same page for any address."""
    link = invites.live_link(token)
    if link is None:
        return render(request, "accounts/invites/join.html", {"dead": True}, status=404)
    address = request.session.get("join_check_email")
    if not address:
        return redirect("join", token=token)
    response = render(
        request,
        "accounts/invites/join_check_email.html",
        {"join_club": link.club, "link": link, "address": address},
    )
    return _no_shared_cache(response)


def _user_key(request, **kwargs):
    """Rate-limit key: the signed-in user, else the client IP."""
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"
    return client_limit_key(request)


@require_POST
@rate_limit(
    prefix="join_resend",
    limit=lambda: settings.RATELIMIT_JOIN_RESEND_ATTEMPTS,
    window=lambda: settings.RATELIMIT_JOIN_RESEND_WINDOW,
    key_func=_user_key,
    count_methods=("POST",),
    html_429=True,
)
def join_resend(request, token):
    """Send a new confirm link to an account that has not confirmed yet."""
    link = invites.live_link(token)
    if link is None:
        return render(request, "accounts/invites/join.html", {"dead": True}, status=404)
    if not request.user.is_authenticated:
        return redirect_to_login(reverse("join", args=[token]))
    if request.user.email_unconfirmed_since is None:
        return redirect("join", token=token)
    if send_failed(send_confirm(request, request.user, link)):
        messages.error(request, SEND_FAILED)
    else:
        messages.success(request, f"We sent a new link to {request.user.email}.")
    return redirect("join", token=token)


@require_http_methods(["GET", "POST"])
def join_confirm(request, raw):
    """GET shows a Confirm button. POST confirms the email. Does not sign the person in."""
    posted = request.method == "POST"
    tok = confirm(raw) if posted else tokens.peek(raw, PURPOSE)
    if tok is None:
        found = tokens.find(raw, PURPOSE)
        link_token = found.extra.get("link") if found is not None else None
        template, context = "accounts/invites/join_confirmed.html", {"ok": False}
    else:
        link_token = tok.extra.get("link")
        template = (
            "accounts/invites/join_confirmed.html"
            if posted
            else ("accounts/invites/join_confirm.html")
        )
        context = {"ok": True}
        if posted:
            approved = invites.auto_approve(tok.user, tok.club)
            if approved is not None:
                email_approved(request, approved)
                context["joined_club"] = approved.club
    context["link_token"] = link_token
    return _no_shared_cache(render(request, template, context))
