"""Views for the adjustment line of a sheet number."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.htmx import htmx_or_redirect, is_htmx
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.models import Character

from . import adjustments, numbers, panel_numbers
from .forms_adjust import AdjustNumberForm

TEMPLATE = "character_build/_adjust_modal.html"


def _modal(request, character, number, form, status=200):
    context = {
        "character": character,
        "form": form,
        "w": panel_numbers.working(number),
        "number": number,
        "changes": adjustments.recent_changes(character, number.target, number.key),
        "has_row": number.adjustment is not None,
        "action_url": panel_numbers.adjust_url(request.club.slug, character.pk, number),
    }
    return render(request, TEMPLATE, context, status=status)


@club_member_required
@require_http_methods(["GET", "POST"])
def adjust(request, club_slug, pk, target, key=""):
    """Set or clear the adjustment of one number (GET shows the modal, POST saves)."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not adjustments.can_adjust(request.user, character):
        raise PermissionDenied
    number = numbers.sheet_numbers(character).get((target, key))
    if number is None:
        raise Http404
    sheet_url = redirect("characters:detail", club_slug=club_slug, pk=character.pk).url
    if request.method == "GET":
        if not is_htmx(request):
            return redirect(sheet_url)
        row = number.adjustment.source if number.adjustment is not None else None
        initial = {"amount": row.amount, "note": row.note} if row is not None else None
        return _modal(request, character, number, AdjustNumberForm(initial=initial))
    if request.POST.get("action") == "clear":
        try:
            adjustments.clear_adjustment(character, target, key, request.membership)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, f"{number.label} adjustment cleared.")
        return htmx_or_redirect(request, sheet_url)
    form = AdjustNumberForm(request.POST)
    if form.is_valid():
        try:
            adjustments.set_adjustment(
                character,
                target,
                key,
                form.cleaned_data["amount"],
                form.cleaned_data["note"],
                request.membership,
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f"{number.label} adjustment saved.")
            return htmx_or_redirect(request, sheet_url)
    if is_htmx(request):
        return _modal(request, character, number, form, status=400)
    messages.error(request, "That did not save. Check the form and try again.")
    return redirect(sheet_url)
