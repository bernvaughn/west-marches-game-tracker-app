"""Approval provider for the navbar indicator (U26)."""

from django.urls import reverse

from player_characters.models import Character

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


def left_characters_qs(club):
    """Living, unarchived characters whose owner has left the club or was deactivated."""
    return (
        Character.objects.filter(club=club, owner__deactivated_at__isnull=False)
        .living()
        .not_archived()
    )


def left_characters(request):
    club = getattr(request, "club", None)
    if club is None or not is_club_admin(request.user, club):
        return None
    url = reverse("accounts:index", args=[club.slug]) + "?status=deactivated"
    return ("Characters of people who left", left_characters_qs(club).count(), url)
