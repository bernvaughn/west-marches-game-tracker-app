"""To-do badges for the character switcher, loaded after the page.

Returns one out-of-band span per living character that has to-dos. Only the
current member's own characters in this club are included, so another
member's character never shows here.
"""

from django.shortcuts import render
from django.views.decorators.http import require_GET

from accounts.dashboard_ready import todo_count
from accounts.permissions import club_member_required
from player_characters import life
from player_characters.selection import own_characters


@require_GET
@club_member_required
def todo_badges(request, club_slug):
    """HTML fragment with an OOB to-do badge for each character that has one.

    Characters with no to-dos (and dead or archived ones) send nothing, so
    their invisible slot placeholder stays in place and nothing jumps.
    """
    pairs = []
    for character in own_characters(request):
        if not life.can_act(character):
            continue
        count = todo_count(request, request.club, character, request.membership)
        if count > 0:
            pairs.append((character, count))
    return render(
        request,
        "player_characters/characters/_todo_badges.html",
        {"pairs": pairs},
    )
