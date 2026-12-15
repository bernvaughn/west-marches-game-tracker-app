"""Views to offer, cancel, accept and decline a club transfer."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.html import format_html
from django.views.decorators.http import require_POST

from config import plans

from .. import transfers
from ..forms.transfers import TransferOfferForm
from ..models import ClubTransfer
from ..plan_limits import plan_for_user, smallest_fitting_plan


def _error(request, err):
    if err.plans_link:
        message = format_html('{} <a href="{}">See the plans</a>', err.message, reverse("plans"))
    else:
        message = err.message
    messages.error(request, message)


@login_required
def club_transfer(request, club_slug):
    club = request.club
    if not transfers.can_send(request.user, club):
        raise PermissionDenied
    transfers.expire_stale(club)
    form = TransferOfferForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            transfer = transfers.offer(club, form.cleaned_data["email"], request.user)
        except transfers.TransferError as err:
            form.add_error("email", err.message)
        else:
            messages.success(request, f"Offer sent to {transfer.to_owner.email}.")
            plan = plan_for_user(transfer.to_owner)
            over = transfers.over_limits(club, plan)
            if over:
                messages.warning(
                    request,
                    f"{club.name} is over the {plans.PLAN_NAMES[plan]} plan's limits for "
                    f"{', '.join(over)}. It moves whole but cannot grow until it fits.",
                )
            return redirect("accounts:club_transfer", club_slug=club.slug)
    pending = transfers.pending_for_club(club)
    fits = smallest_fitting_plan(club)
    pending_over = []
    if pending is not None:
        pending_over = transfers.over_limits(club, plan_for_user(pending.to_owner))
    return render(
        request,
        "accounts/clubs/transfer.html",
        {
            "form": form,
            "pending": pending,
            "pending_over": pending_over,
            "fits_name": plans.PLAN_NAMES[fits] if fits else None,
        },
    )


@login_required
@require_POST
def transfer_cancel(request, club_slug, pk):
    transfer = get_object_or_404(ClubTransfer, pk=pk, club=request.club)
    try:
        transfers.cancel(transfer, request.user)
    except transfers.TransferError as err:
        _error(request, err)
    else:
        messages.success(request, "The offer is cancelled.")
    return redirect("accounts:club_transfer", club_slug=request.club.slug)


@login_required
@require_POST
def transfer_accept(request, pk):
    transfer = get_object_or_404(ClubTransfer, pk=pk, to_owner=request.user)
    try:
        transfers.accept(transfer, request.user)
    except transfers.TransferError as err:
        _error(request, err)
    else:
        messages.success(
            request,
            format_html(
                '{} is yours now. <a href="{}">Open the club</a>',
                transfer.club_name,
                reverse("club_home", args=[transfer.club_slug]),
            ),
        )
    return redirect("home")


@login_required
@require_POST
def transfer_decline(request, pk):
    transfer = get_object_or_404(ClubTransfer, pk=pk, to_owner=request.user)
    try:
        transfers.decline(transfer, request.user)
    except transfers.TransferError as err:
        _error(request, err)
    else:
        messages.success(request, f"You declined {transfer.club_name}.")
    return redirect("home")
