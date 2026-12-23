"""Switch a character's AC between by hand and worked out."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.models import Character

from . import method as ac_method
from .forms_method import MethodForm
from .models import CharacterAc


def _allowed(user, character, to):
    if to == CharacterAc.Method.WORKED:
        return ac_method.can_work_out(user, character)
    return ac_method.can_go_back(user, character)


@club_member_required
@require_http_methods(["GET", "POST"])
def method(request, club_slug, pk):
    """GET shows the preview and a confirm button. POST switches the method."""
    character = club_get_object_or_404(request, Character, pk=pk)
    source = request.POST if request.method == "POST" else request.GET
    form = MethodForm(source)
    if not form.is_valid():
        raise Http404
    to = form.cleaned_data["to"]
    if not _allowed(request.user, character, to):
        raise PermissionDenied
    sheet_url = (
        reverse("characters:detail", args=[club_slug, character.pk])
        + "?tab=abilities#sheet-armor-class"
    )
    action_url = reverse("character_ac:method", args=[club_slug, character.pk])
    if request.method == "POST":
        try:
            ac_method.switch(character, to, request.membership)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, f"Armor class is now {CharacterAc.Method(to).label.lower()}.")
        return htmx_or_redirect(request, sheet_url)
    context = {
        "character": character,
        "to": to,
        "change": ac_method.preview(character, to),
        "sheet_url": sheet_url,
        "action_url": action_url,
    }
    return render_modal_or_page(
        request, "character_ac/_method_modal.html", "character_ac/method.html", context
    )
