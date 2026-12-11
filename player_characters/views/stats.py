"""Character stats page view (U174)."""

from django.shortcuts import render

from accounts.permissions import club_member_required
from player_characters.stats import cards_for, request_viewer
from player_characters.stats.data import stats_cache


@club_member_required
def stats(request, club_slug):
    """Character stats page: a grid of cards built from discovered plugins."""
    with stats_cache():
        cards = cards_for(request.club, request_viewer(request))
    import sys
    print(f"DEBUG stats view: club={request.club.slug}, cards={[c['card'].key for c in cards]}", file=sys.stderr)
    return render(
        request,
        "player_characters/stats/page.html",
        {"cards": cards, "viewer": request_viewer(request)},
    )
