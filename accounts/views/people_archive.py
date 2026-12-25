from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from player_characters import life
from player_characters.models import Character

from ..models import Membership
from ..permissions import club_admin_required
from ..scoping import club_get_object_or_404


@club_admin_required
@require_http_methods(["GET", "POST"])
def member_archive_characters(request, club_slug, pk):
    membership = club_get_object_or_404(request, Membership, pk=pk)
    if membership.deactivated_at is None:
        raise Http404
    who = membership.user.display_name or membership.user.email
    people_url = reverse("accounts:index", args=[club_slug]) + "?status=deactivated"
    characters = list(
        Character.objects.filter(club=request.club, owner=membership)
        .living()
        .not_archived()
        .order_by("name")
    )
    if not characters:
        messages.info(request, f"{who} has no characters to archive.")
        return redirect(people_url)
    if request.method == "POST":
        done = []
        with transaction.atomic():
            for c in characters:
                try:
                    life.archive(
                        c, by=request.membership, note="Archived after the owner left the club."
                    )
                except life.LifeError:
                    continue
                done.append(c.name)
        if done:
            noun = "character" if len(done) == 1 else "characters"
            messages.success(request, f"Archived {len(done)} {noun} of {who}: {', '.join(done)}.")
        return redirect(people_url)
    ctx = {"who": who, "characters": characters, "people_url": people_url}
    return render(request, "accounts/people/archive_characters.html", ctx)
