"""Name and remove guest GMs for a session."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.names import person_name
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404

from .. import session_guests
from ..models import PlaySession, SessionGuestGM


def _back(request, session):
    url = reverse("play_sessions:session_detail", args=[request.club.slug, session.pk])
    return redirect(f"{url}#section-tables")


@club_member_required
@require_POST
def session_guest_add(request, club_slug, pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    if not session_guests.can_name(request.user, session):
        raise PermissionDenied
    form = session_guests.GuestPickForm(request.POST, session=session)
    if not form.is_valid():
        messages.error(request, "Pick a player of the club.")
        return _back(request, session)
    membership = form.cleaned_data["membership"]
    try:
        with transaction.atomic():
            SessionGuestGM.objects.create(
                session=session, membership=membership, added_by=request.user
            )
    except IntegrityError:
        messages.error(request, "That person is already a guest GM for this session.")
        return _back(request, session)
    messages.success(request, f"{person_name(membership.user)} is a guest GM for this session.")
    return _back(request, session)


@club_member_required
@require_POST
def session_guest_remove(request, club_slug, pk, guest_pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    if not session_guests.can_name(request.user, session):
        raise PermissionDenied
    try:
        guest = SessionGuestGM.objects.select_related("membership__user").get(
            session=session, pk=guest_pk
        )
    except SessionGuestGM.DoesNotExist:
        raise Http404("No such guest GM") from None
    name = person_name(guest.membership.user)
    guest.delete()
    messages.success(request, f"{name} is no longer a guest GM for this session.")
    return _back(request, session)
