from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render

from ..memberships import deactivate_membership
from ..models import Membership, Message


@login_required
def leave_club(request, club_slug):
    club = request.club
    membership = request.membership
    if membership is None:
        raise Http404("No membership")
    is_owner = club.owner_id == request.user.pk
    last_admin = (
        not is_owner
        and membership.is_club_admin
        and not Membership.objects.current()
        .filter(club=club, is_club_admin=True)
        .exclude(pk=membership.pk)
        .exists()
    )
    error = None
    if request.method == "POST" and not (is_owner or last_admin):
        with transaction.atomic():
            error = deactivate_membership(
                club, membership, by=request.user, reason=Membership.Reason.LEFT
            )
            if error is None:
                name = request.user.display_name or "A member"
                Message.objects.create(
                    club=club,
                    sender=membership,
                    kind=Message.Kind.MESSAGE,
                    body=f"{name} left the club.",
                )
        if error is None:
            messages.success(request, f"You left {club.name}.")
            return redirect("home")
    return render(
        request,
        "accounts/clubs/leave.html",
        {"is_owner": is_owner, "last_admin": last_admin, "error": error},
    )
