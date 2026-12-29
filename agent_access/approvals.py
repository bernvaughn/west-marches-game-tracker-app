"""Approval providers for the navbar indicator (U26)."""

from django.urls import reverse

from accounts.permissions import is_club_admin, is_game_master

from .change_kinds import game_master_keys
from .models import ProposedBatch, ProposedChange, ProposedItem


def pending_batches(request):
    club = getattr(request, "club", None)
    if club is None or not is_game_master(request.user, club):
        return None
    count = ProposedBatch.objects.for_club(club).filter(status=ProposedBatch.Status.PENDING).count()
    return ("Agent batches", count, reverse("agent_access:batches", args=[club.slug]))


def pending_proposed_items(request):
    club = getattr(request, "club", None)
    if club is None:
        return None
    if not is_club_admin(request.user, club):
        return None
    count = ProposedItem.objects.for_club(club).filter(status=ProposedItem.Status.PENDING).count()
    return ("Proposed items", count, reverse("agent_access:proposed_items", args=[club.slug]))


def reviewable_changes(user, club):
    """Return top-level proposals for the list, navbar and inbox, or None for a non-reviewer."""
    changes = ProposedChange.objects.for_club(club).filter(parent__isnull=True)
    if is_club_admin(user, club):
        return changes
    if is_game_master(user, club):
        return changes.filter(kind__in=game_master_keys())
    return None


def pending_changes(request):
    club = getattr(request, "club", None)
    if club is None:
        return None
    changes = reviewable_changes(request.user, club)
    if changes is None:
        return None
    count = changes.filter(status=ProposedChange.Status.PENDING).count()
    return ("Proposed changes", count, reverse("agent_access:changes", args=[club.slug]))
