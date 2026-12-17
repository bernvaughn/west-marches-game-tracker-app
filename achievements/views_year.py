from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import can_view_inventory, club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.models import Character

from . import year_review as data
from .rules import club_today


@club_member_required
def year_current(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    year = club_today(character.club).year
    return redirect("achievements_year:detail", club_slug=club_slug, pk=character.pk, year=year)


@club_member_required
def year_review(request, club_slug, pk, year):
    character = club_get_object_or_404(request, Character, pk=pk)
    years = data.allowed_years(character)
    if year not in years:
        raise Http404("No review for that year.")
    review = data.build(character, year, show_private=can_view_inventory(request.user, character))
    return render(
        request,
        "achievements/year_review.html",
        {
            "character": character,
            "review": review,
            "years": years,
            "sheet_url": reverse("characters:detail", args=[club_slug, character.pk]),
        },
    )
