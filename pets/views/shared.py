"""Shared view of the pets that club members show to others (story U280)."""

from django.core.paginator import Paginator
from django.shortcuts import render

from accounts.permissions import club_member_required
from pets.models import Pet


@club_member_required
def shared(request, club_slug):
    """Show owned, shown-to-others pets for this club, read only, 24 per page."""
    club = request.club
    pets_qs = (
        Pet.objects.for_club(club)
        .filter(
            status=Pet.Status.OWNED,
            shown_to_others=True,
            character__archived_at__isnull=True,
        )
        .select_related("character")
        .order_by("name", "pk")
    )
    paginator = Paginator(pets_qs, 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "club": club,
        "page_obj": page_obj,
    }
    return render(request, "pets/shared.html", context)
