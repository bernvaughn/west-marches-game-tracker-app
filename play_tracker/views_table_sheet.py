"""The table sheet: a print page with empty boxes for one character."""

from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.permissions import can_view_inventory, club_member_required
from accounts.scoping import club_get_object_or_404
from play_sessions.core import club_today
from player_characters.models import Character

from . import printing
from .tracker import tracker_for


@club_member_required
@require_http_methods(["GET", "POST"])
def table_sheet(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_view_inventory(request.user, character):
        raise Http404
    if request.method == "POST":
        printing.mark_printed(character)
        return HttpResponse(status=204)
    sheet = printing.sheet_context(
        tracker_for(character), club_today(request.club), character=character
    )
    return render(
        request,
        "play_tracker/table_sheet.html",
        {
            "character": character,
            "sheet": sheet,
            "sheet_url": reverse("characters:detail", args=[request.club.slug, character.pk]),
        },
    )
