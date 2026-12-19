"""The list of play copies, rename and delete."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import can_view_inventory, club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import life
from player_characters.models import Character

from . import access
from .forms_list import RenameForm
from .models import PlayCopy


def _list_url(request, character_id):
    return reverse("play_tracker:list", args=[request.club.slug, character_id])


def _trackable_copy_or_404(request, copy_pk):
    copy = access.get_copy_or_404(request, copy_pk)
    if not access.can_track(request.user, copy):
        raise Http404
    return copy


@club_member_required
@require_GET
def copies(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_view_inventory(request.user, character):
        raise Http404
    rows = (
        PlayCopy.objects.for_club(request.club)
        .live()
        .filter(character=character)
        .select_related("started_by__user")
        .order_by("-started_at", "-id")
    )
    return render(
        request,
        "play_tracker/play_copies.html",
        {
            "character": character,
            "copies": rows,
            "can_manage": life.can_act(character),
            "sheet_url": reverse("characters:detail", args=[request.club.slug, character.pk]),
        },
    )


@club_member_required
@require_POST
def rename(request, club_slug, copy_pk):
    copy = _trackable_copy_or_404(request, copy_pk)
    form = RenameForm(request.POST)
    if form.is_valid():
        copy.name = form.cleaned_data["name"]
        copy.save(update_fields=["name"])
        messages.success(request, f"Renamed to {copy.display_name}.")
    else:
        for errors in form.errors.values():
            messages.error(request, errors[0])
    return redirect(_list_url(request, copy.character_id))


@club_member_required
@require_http_methods(["GET", "POST"])
def delete(request, club_slug, copy_pk):
    copy = _trackable_copy_or_404(request, copy_pk)
    list_url = _list_url(request, copy.character_id)
    if request.method == "GET":
        ctx = {
            "copy": copy,
            "confirm_url": reverse("play_tracker:delete", args=[request.club.slug, copy.pk]),
            "list_url": list_url,
        }
        return render_modal_or_page(
            request,
            "play_tracker/_delete_copy_modal.html",
            "play_tracker/delete_copy.html",
            ctx,
        )
    name = copy.display_name
    copy.soft_delete()
    messages.success(request, f"Deleted {name}.")
    return htmx_or_redirect(request, list_url, trigger={"appModalClose": True})
