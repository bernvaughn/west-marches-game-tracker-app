"""The admin queue of people who asked to join (story U557)."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from .. import invites
from ..models import JoinRequest
from ..permissions import club_admin_required
from ..plan_limits import LimitReached
from ..scoping import club_get_object_or_404, club_queryset

Source = JoinRequest.Source
Status = JoinRequest.Status


def _page(request, plan_notice=None):
    offers = (
        club_queryset(request, JoinRequest)
        .filter(source=Source.EMAIL, status=Status.PENDING, expires_at__gt=timezone.now())
        .select_related("user", "created_by")
        .order_by("expires_at")
    )
    return render(
        request,
        "accounts/invites/requests.html",
        {
            "asked": invites.pending_for_club(request.club).select_related("link"),
            "offers": offers,
            "plan_notice": plan_notice,
        },
    )


def _name(jr):
    return jr.user.display_name or jr.user.email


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
