"""Accept or decline an email offer to join a club. Story U558."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .. import invites
from ..models import JoinRequest
from ..plan_limits import LimitReached


def _offer(request, pk):
    """The offer with pk for the signed-in person, else 404."""
    return get_object_or_404(
        JoinRequest.objects.select_related("club", "created_by"),
        pk=pk,
        user=request.user,
        source=JoinRequest.Source.EMAIL,
    )


@login_required
@require_http_methods(["GET", "POST"])
def offer_accept(request, pk):
    offer = _offer(request, pk)
    if request.method == "POST":
        try:
            invites.accept_offer(offer, request.user)
        except LimitReached as exc:
            messages.error(request, exc.message)
            return redirect("home")
        except invites.InviteError as err:
            messages.error(request, err.message)
            return redirect("home")
        messages.success(request, f"You joined {offer.club.name}.")
        return redirect("club_home", club_slug=offer.club.slug)

    if offer.status != JoinRequest.Status.PENDING:
        state = "closed"
    elif offer.is_expired():
        state = "expired"
    else:
        state = "open"
    roles = []
    if offer.is_club_admin:
        roles.append("Club admin")
    if offer.is_game_master:
        roles.append("Game master")
    if not roles:
        roles.append("Player")
    return render(
        request,
        "accounts/invites/offer.html",
        {"offer": offer, "state": state, "roles": roles},
    )


@login_required
@require_POST
def offer_decline(request, pk):
    offer = _offer(request, pk)
    try:
        invites.decline_offer(offer, request.user)
    except invites.InviteError as err:
        messages.error(request, err.message)
    else:
        messages.success(request, f"You declined the invitation to {offer.club.name}.")
    return redirect("home")
