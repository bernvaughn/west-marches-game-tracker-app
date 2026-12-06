"""Approval providers for player-item review (U160, P26)."""

from django.urls import reverse

from player_items.models import PlayerItem


def open_review_group_count(club):
    """Number of open review groups (distinct name_key) for a club."""
    return (
        PlayerItem.objects.for_club(club)
        .filter(review=PlayerItem.Review.OPEN)
        .values("name_key")
        .distinct()
        .count()
    )


def pending_player_item_reviews(request):
    """'Player items to review' entry for club admins."""
    club = getattr(request, "club", None)
    if club is None:
        return None
    membership = getattr(request, "membership", None)
    user = getattr(request, "user", None)
    if membership is None or user is None:
        return None
    if not (user.is_superuser or membership.is_club_admin):
        return None
    count = open_review_group_count(club)
    return ("Player items to review", count, reverse("player_items:review", args=[club.slug]))
