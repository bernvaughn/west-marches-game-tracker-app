"""Approval providers for the navbar indicator and the home card (U26, U1360)."""

from django.urls import reverse

from . import invites
from .models import Message
from .permissions import is_club_admin


def open_messages(request):
    club = getattr(request, "club", None)
    if club is None or not is_club_admin(request.user, club):
        return None
    count = (
        Message.objects.for_club(club)
        .filter(status=Message.Status.OPEN)
        .exclude(kind=Message.Kind.REWARD_REQUEST)
        .count()
    )
    return ("Messages", count, reverse("accounts:message_inbox", args=[club.slug]))


def waiting_join_requests(request):
    club = getattr(request, "club", None)
    if club is None or not is_club_admin(request.user, club):
        return None
    count = invites.pending_for_club(club).count()
    return ("People waiting to join", count, reverse("invites:requests", args=[club.slug]))
