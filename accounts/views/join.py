"""Join a club through an invite link. Story U556."""

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.ratelimit import client_limit_key, rate_limit
from mail import tokens

from .. import invites
from ..forms.join import JoinSignUpForm
from ..forms.join_confirm import JoinConfirmPasswordForm
from ..join_confirm import (
    PURPOSE,
    SEND_FAILED,
    confirm,
    email_admins,
    email_admins_for_user,
    email_approved,
    send_confirm,
    send_existing_notice,
    send_failed,
)
from ..models import JoinRequest, Membership, User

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
    member_count = (
        Membership.objects.current()
        .filter(
            club=club,
            is_game_master=False,
            is_club_admin=False,
            user__last_login__isnull=False,
        )
        .count()
    )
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
            jr = invites.request_to_join(link, request.user)
        except invites.InviteError as err:
            messages.error(request, err.message)
        else:
            if request.user.email_unconfirmed_since is None:
                approved = invites.auto_approve(request.user, club)
                if approved is not None:
                    email_approved(request, approved)
                    messages.success(request, f"You joined {club.name} as a player.")
                    return redirect("club_home", club.slug)
                if pending is None:
                    email_admins(request, jr)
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
            "auto": link.auto_approve,
            "sent_to": (
                request.session.get("join_check_email")
                if not request.user.is_authenticated
                else None
            ),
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
            if user is not None:
                request.session["join_signup_user"] = user.pk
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
    """Send a new confirm link to an account that has not confirmed yet.

    A signed-out person who just signed up has the check-email session marker. They get the
    same message for a new and a taken address, so the page does not show which exists.
    """
    link = invites.live_link(token)
    if link is None:
        return render(request, "accounts/invites/join.html", {"dead": True}, status=404)
    if not request.user.is_authenticated:
        address = request.session.get("join_check_email")
        if not address:
            return redirect_to_login(reverse("join", args=[token]))
        _resend_signed_out(request, link, address)
        messages.success(request, f"We sent a new email to {address}.")
        return redirect("join_check_email", token=token)
    if request.user.email_unconfirmed_since is None:
        return redirect("join", token=token)
    if send_failed(send_confirm(request, request.user, link)):
        messages.error(request, SEND_FAILED)
    else:
        messages.success(request, f"We sent a new link to {request.user.email}.")
    return redirect("join", token=token)


def _resend_signed_out(request, link, address):
    """Send the sign-up email again to the browser that just signed up."""
    user_id = request.session.get("join_signup_user")
    if user_id:
        user = User.objects.filter(pk=user_id).first()
        if user is not None and user.email_unconfirmed_since is not None:
            if send_failed(send_confirm(request, user, link)):
                logger.warning("Join confirm email for user %s was not sent", user.pk)
        return
    user = User.objects.filter(email__iexact=address).first()
    if user is not None:
        send_existing_notice(request, user, link)


def _pending_on_auto_link(user, club):
    """True when the person's pending link request sits on an auto-approve link."""
    return JoinRequest.objects.filter(
        club=club,
        user=user,
        source=JoinRequest.Source.LINK,
        status=JoinRequest.Status.PENDING,
        link__auto_approve=True,
    ).exists()


def _is_signup_browser(request, user):
    if request.user.is_authenticated:
        return request.user.pk == user.pk
    return user.is_active and request.session.get("join_signup_user") == user.pk


@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("new_password1", "new_password2")
def join_confirm(request, raw):
    """Only the sign-up browser can keep the original password."""
    tok = tokens.peek(raw, PURPOSE)
    if tok is not None:
        form = None
        if not _is_signup_browser(request, tok.user):
            data = request.POST if request.method == "POST" else None
            form = JoinConfirmPasswordForm(tok.user, data)

        if request.method == "GET" or (form is not None and not form.is_valid()):
            context = {
                "link_token": tok.extra.get("link"),
                "auto": _pending_on_auto_link(tok.user, tok.club),
                "form": form,
            }
            return _no_shared_cache(render(request, "accounts/invites/join_confirm.html", context))

        password = form.cleaned_data["new_password1"] if form is not None else None
        tok = confirm(raw, new_password=password)

    if tok is None:
        found = tokens.find(raw, PURPOSE)
        context = {"ok": False, "link_token": found.extra.get("link") if found else None}
        return _no_shared_cache(render(request, "accounts/invites/join_confirmed.html", context))

    return _no_shared_cache(_after_confirmation(request, tok))


def _after_confirmation(request, tok):
    user = tok.user
    link_token = tok.extra.get("link")
    signed_in = request.user.is_authenticated and request.user.pk == user.pk
    if request.user.is_anonymous and user.is_active:
        auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        signed_in = True
    if signed_in:
        request.session.pop("join_signup_user", None)
        request.session.pop("join_check_email", None)

    approved = invites.auto_approve(user, tok.club)
    email_admins_for_user(request, user)
    if signed_in and approved is not None:
        messages.success(request, f"You joined {approved.club.name} as a player.")
        return redirect("club_home", approved.club.slug)
    if signed_in and link_token:
        messages.success(request, "Email confirmed.")
        return redirect("join", token=link_token)

    context = {"ok": True, "link_token": link_token}
    if approved is not None:
        email_approved(request, approved)
        context["joined_club"] = approved.club
    else:
        context["waiting_on_auto"] = _pending_on_auto_link(user, tok.club)
    return render(request, "accounts/invites/join_confirmed.html", context)
