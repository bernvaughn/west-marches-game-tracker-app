"""Mark an owned item as worn for AC."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_build import adjustments
from items import armor
from items.models import Item
from player_characters.models import Character

from . import unworn, wearing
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
        "wear_title": "Take off or change" if mark else "Apply to AC",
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


@club_member_required
@require_POST
def wear_suggested(request, club_slug, pk):
    """Wear the suggested armour and shield at once."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not adjustments.can_adjust(request.user, character):
        raise PermissionDenied
    gear = unworn.unworn_gear(character)
    sheet_url = reverse("characters:detail", args=[club_slug, character.pk])
    if not gear:
        messages.info(request, "Nothing to wear.")
        return htmx_or_redirect(request, sheet_url)
    try:
        with transaction.atomic():
            if gear.armor:
                wearing.set_mark(character, gear.armor, "armor", request.membership)
            if gear.shield:
                wearing.set_mark(character, gear.shield, "shield", request.membership)
    except wearing.WearError as error:
        messages.error(request, str(error))
    else:
        names = " and ".join(item.name for item in gear.items)
        verb = "counts" if len(gear.items) == 1 else "count"
        messages.success(request, f"{names} now {verb} for AC.")
    return htmx_or_redirect(request, sheet_url)


@club_member_required
@require_POST
def dismiss_unworn(request, club_slug, pk):
    """Stop the notice for the items it now suggests."""
    character = club_get_object_or_404(request, Character, pk=pk)
    if not adjustments.can_adjust(request.user, character):
        raise PermissionDenied
    gear = unworn.unworn_gear(character)
    if gear:
        unworn.dismiss(character, gear.items, request.membership)
        names = " and ".join(item.name for item in gear.items)
        messages.success(request, f"Got it. We will not ask about {names} again.")
    return htmx_or_redirect(request, reverse("characters:detail", args=[club_slug, character.pk]))
