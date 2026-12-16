"""Character stats page view (U174)."""

from django.shortcuts import render
from django.shortcuts import get_object_or_404

from accounts.permissions import club_member_required
from player_characters.stats import cards_for, request_viewer
from player_characters.stats.data import stats_cache
from player_characters.models import Character


@club_member_required
def stats(request, club_slug, pk):
    """Character stats page: a grid of cards built from discovered plugins."""
    character = get_object_or_404(Character, pk=pk)
    with stats_cache():
        cards = cards_for(request.club, request_viewer(request))
    return render(
        request,
        "player_characters/stats/page.html",
        {"cards": cards, "viewer": request_viewer(request)},
    )