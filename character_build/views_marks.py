"""Views for manual proficiency marks."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render

from accounts.htmx import htmx_or_redirect, is_htmx
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.models import Character

from .choices import can_make_pick
from .forms_marks import ProficiencyMarksForm

TEMPLATE = "character_build/_marks_modal.html"


@club_member_required
def marks(request, club_slug, pk):
    """Edit the manual proficiency marks (GET shows the modal, POST saves)."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_make_pick(request.user, character):
        raise PermissionDenied
    sheet_url = redirect("characters:detail", club_slug=club_slug, pk=character.pk).url
    if request.method == "POST":
        form = ProficiencyMarksForm(request.POST, character=character)
        if form.is_valid():
            form.save(character, by=request.membership)
            messages.success(request, "Proficiencies saved.")
            return htmx_or_redirect(request, sheet_url)
        if is_htmx(request):
            return render(request, TEMPLATE, {"character": character, "form": form}, status=400)
        messages.error(request, "That did not save. Check the form and try again.")
        return redirect(sheet_url)
    if is_htmx(request):
        form = ProficiencyMarksForm(character=character)
        return render(request, TEMPLATE, {"character": character, "form": form})
    return redirect(sheet_url)
