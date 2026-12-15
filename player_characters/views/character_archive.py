"""Views for archiving and unarchiving characters (U144)."""

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required, is_club_admin, is_game_master
from accounts.plan_limits import LimitReached
from accounts.scoping import club_get_object_or_404

from ..access import owns_character
from ..life import LifeError
from ..life import archive as life_archive
from ..life import unarchive as life_unarchive
from ..models import Character


@club_member_required
def archive(request, club_slug, pk):
    """Archive a character."""
    character = club_get_object_or_404(request, Character, pk=pk)
    _require_can_manage(request, character)

    sheet = redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    sheet_url = sheet.url

    class ArchiveNoteForm(forms.Form):
        note = forms.CharField(
            required=False,
            max_length=500,
            widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Optional note"}),
            label="Note",
        )

    if request.method == "POST":
        form = ArchiveNoteForm(request.POST)
        if form.is_valid():
            try:
                life_archive(character, by=request.membership, note=form.cleaned_data["note"])
            except LifeError as exc:
                form.add_error(None, str(exc))
            else:
                msg = f"{character.name} was archived. Their stall is closed."
                messages.success(request, msg)
                return htmx_or_redirect(request, sheet_url)
    else:
        form = ArchiveNoteForm()

    ctx = {"character": character, "mode": "archive", "form": form}
    return render_modal_or_page(
        request,
        "player_characters/characters/_archive_modal.html",
        "player_characters/characters/archive.html",
        ctx,
    )


@club_member_required
def unarchive(request, club_slug, pk):
    """Unarchive a character."""
    character = club_get_object_or_404(request, Character, pk=pk)
    _require_can_manage(request, character)

    plan_notice = None
    sheet = redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    sheet_url = sheet.url

    class ArchiveNoteForm(forms.Form):
        note = forms.CharField(
            required=False,
            max_length=500,
            widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Optional note"}),
            label="Note",
        )

    if request.method == "POST":
        form = ArchiveNoteForm(request.POST)
        if form.is_valid():
            try:
                life_unarchive(character, by=request.membership, note=form.cleaned_data["note"])
            except LifeError as exc:
                form.add_error(None, str(exc))
            except LimitReached as exc:
                plan_notice = exc.message
            else:
                msg = f"{character.name} was unarchived. Their stall stays closed."
                messages.success(request, msg)
                return htmx_or_redirect(request, sheet_url)
    else:
        form = ArchiveNoteForm()

    ctx = {"character": character, "mode": "unarchive", "form": form, "plan_notice": plan_notice}
    return render_modal_or_page(
        request,
        "player_characters/characters/_archive_modal.html",
        "player_characters/characters/archive.html",
        ctx,
    )


def _require_can_manage(request, character):
    """Raise PermissionDenied unless the user can manage this character."""
    user = request.user
    club = request.club
    if user.is_superuser:
        return
    if owns_character(user, character):
        return
    if is_game_master(user, club):
        return
    if is_club_admin(user, club):
        return
    raise PermissionDenied
