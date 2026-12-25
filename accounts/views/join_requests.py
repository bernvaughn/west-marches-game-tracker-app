"""The admin queue of people who asked to join (story U557)."""

import math

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .. import invites
from ..join_confirm import SEND_FAILED, email_approved, send_confirm, send_failed, take_resend_slot
from ..models import JoinRequest
from ..names import person_label
from ..permissions import club_admin_required
from ..plan_limits import LimitReached
from ..scoping import club_get_object_or_404

Source = JoinRequest.Source
Status = JoinRequest.Status


def _page(request, plan_notice=None):
    return render(
        request,
        "accounts/invites/requests.html",
        {
            "asked": invites.pending_for_club(request.club).select_related("link"),
            "unconfirmed": invites.unconfirmed_for_club(request.club),
            "plan_notice": plan_notice,
        },
    )


def _name(jr):
    return person_label(jr.user, True)


@club_admin_required
@require_http_methods(["GET"])
def requests(request, club_slug):
    return _page(request)


@club_admin_required
@require_POST
def approve(request, club_slug, pk):
    jr = club_get_object_or_404(request, JoinRequest, pk=pk)
    try:
        invites.approve(jr, by=request.user)
    except LimitReached as exc:
        return _page(request, plan_notice=exc.message)
    except invites.InviteError as err:
        messages.error(request, err.message)
    else:
        messages.success(request, f"{_name(jr)} joined the club as a player.")
        result = email_approved(request, jr)
        if result is not None and result.status == "failed":
            messages.warning(request, f"We could not email {_name(jr)}. Email is off on this site.")
    return redirect("invites:requests", club_slug=request.club.slug)


@club_admin_required
@require_POST
def decline(request, club_slug, pk):
    jr = club_get_object_or_404(request, JoinRequest, pk=pk)
    try:
        invites.decline(jr, by=request.user)
    except invites.InviteError as err:
        messages.error(request, err.message)
    else:
        messages.success(request, f"You declined {_name(jr)}.")
    return redirect("invites:requests", club_slug=request.club.slug)


@club_admin_required
@require_POST
def resend(request, club_slug, pk):
    jr = club_get_object_or_404(request, JoinRequest, pk=pk)
    if (
        jr.source != Source.LINK
        or jr.status != Status.PENDING
        or jr.link is None
        or jr.user.email_unconfirmed_since is None
    ):
        messages.info(request, "That person has already confirmed their email.")
    else:
        allowed, retry_after = take_resend_slot(jr.user)
        if not allowed:
            minutes = max(1, math.ceil(retry_after / 60))
            unit = "minute" if minutes == 1 else "minutes"
            messages.error(request, f"You sent this email recently. Try again in {minutes} {unit}.")
        elif send_failed(send_confirm(request, jr.user, jr.link)):
            messages.error(request, SEND_FAILED)
        else:
            messages.success(request, f"We sent a new link to {jr.user.email}.")
    return redirect("invites:requests", club_slug=request.club.slug)
