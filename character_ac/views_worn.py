"""Mark an owned item as worn for AC."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_build import adjustments
from items import armor
from items.models import Item
from player_characters.models import Character

from . import wearing
from .forms_worn import WornForm
from .models import WornItem
from .worn import works_out, worn_state


@club_member_required
@require_http_methods(["GET", "POST"])
def worn(request, club_slug, pk, item_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    item = club_get_object_or_404(request, Item, pk=item_pk)
    if not adjustments.can_adjust(request.user, character):
        raise PermissionDenied
    if not armor.roles_for(item):
        raise Http404
    state = worn_state(character)
    mark = WornItem.objects.filter(character=character, item=item).first()
    held = state.is_held(item.pk)
    if not held and mark is None and request.method == "GET":
        raise Http404
    sheet = reverse("characters:detail", args=[club_slug, character.pk])
    sheet_url = sheet + "?tab=inventory#sheet-inventory"
    form_url = reverse("character_ac:worn", args=[club_slug, character.pk, item.pk])
    status = 200
    if request.method == "POST":
        if request.POST.get("action") == "clear":
            wearing.clear_mark(character, item, request.membership)
            messages.success(request, f"{item.name} no longer counts for AC.")
            return htmx_or_redirect(request, sheet_url)
        form = WornForm(request.POST, item=item, mark=mark)
        if form.is_valid():
            role = form.cleaned_data["role"]
            try:
                wearing.set_mark(character, item, role, request.membership)
            except wearing.WearError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, f"{item.name} now counts for AC as {role}.")
                return htmx_or_redirect(request, sheet_url)
        status = 400 if request.headers.get("HX-Request") else 200
    else:
        form = WornForm(item=item, mark=mark)
    context = {
        "character": character,
        "item": item,
        "form": form,
        "mark": mark,
        "held": held,
        "describe": armor.describe(item, mark.role if mark else None),
        "hand": not works_out(character, state),
        "ac_url": sheet + "?tab=abilities#sheet-armor-class",
        "sheet_url": sheet_url,
        "form_url": form_url,
    }
    return render_modal_or_page(
        request, "character_ac/_worn_modal.html", "character_ac/worn.html", context, status=status
    )
