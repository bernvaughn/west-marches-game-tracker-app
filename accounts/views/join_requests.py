"""The admin queue of people who asked to join (story U557)."""

import logging

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from mail.builders import render_email
from mail.service import queue_email

from .. import invites
from ..models import JoinRequest
from ..permissions import club_admin_required
from ..plan_limits import LimitReached
from ..scoping import club_get_object_or_404, club_queryset

logger = logging.getLogger(__name__)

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


def _email_approved(request, jr):
    """Queue the approval email. Never raises: the approval is already committed."""
    club = request.club
    try:
        subject, text, html = render_email(
            "join_approved",
            "join_approved",
            {
                "subject": f"You joined {club.name}",
                "club": club,
                "club_url": request.build_absolute_uri(reverse("club_home", args=[club.slug])),
            },
            club,
        )
        return queue_email(
            kind="join_approved",
            to=jr.user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=jr.user,
        )
    except Exception:
        logger.exception("Could not queue the join_approved email for request %s", jr.pk)
        return None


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
        result = _email_approved(request, jr)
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
