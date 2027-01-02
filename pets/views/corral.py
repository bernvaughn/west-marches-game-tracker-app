"""Corral page and the owner's actions on a pet: activate, rename, show (P1)."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.htmx import hx_response, is_htmx, set_hx_headers
from accounts.permissions import club_member_required, is_game_master
from pets.history import record_history
from pets.models import Pet
from pets.permissions import can_manage_pets, owner_can_act
from pets.pricing import sale_quote
from pets.services.active import clear_active, set_active
from player_characters.life import act_block_reason
from player_characters.models import Character
from player_characters.selection import selected_character

PAGE_SIZE = 24


def corral(request, club_slug):
    """List the selected character's owned pets, 24 per page.

    A GM or a site admin may view another character's corral with ``?character=<id>``;
    that view is read-only for owner buttons.
    """
    club = request.club
    user = request.user
    membership = request.membership

    can_manage = can_manage_pets(user, club)
    is_gm = is_game_master(user, club)

    character = selected_character(request)
    # Only a GM or a site admin may view another character's corral
    if is_gm:
        wanted = request.GET.get("character", "")
        if wanted.isdigit():
            character = get_object_or_404(Character.objects.for_club(club), pk=int(wanted))

    if character is None:
        return render(
            request,
            "pets/corral.html",
            {
                "club": club,
                "character": None,
                "page_obj": None,
                "can_act": False,
                "can_manage": can_manage,
                "read_only_reason": "Pick a character.",
            },
        )

    is_owner = membership is not None and character.owner_id == membership.id
    if character.is_dead or character.is_archived:
        read_only_reason = act_block_reason(character)
    elif not is_owner:
        read_only_reason = "You are viewing another character's pets."
    else:
        read_only_reason = ""

    can_act = is_owner and not character.is_dead and not character.is_archived

    pets = list(
        Pet.objects.for_club(club)
        .filter(character=character, status=Pet.Status.OWNED)
        .order_by("name")
    )
    for pet in pets:
        pet.quote = sale_quote(pet, club)

    page_obj = Paginator(pets, PAGE_SIZE).get_page(request.GET.get("page"))

    return render(
        request,
        "pets/corral.html",
        {
            "club": club,
            "character": character,
            "page_obj": page_obj,
            "can_act": can_act,
            "can_manage": can_manage,
            "read_only_reason": read_only_reason,
        },
    )


def _owner_pet_or_error(request, pet_id):
    """Club-scoped owned pet, or an :class:`HttpResponseForbidden` with a reason."""
    pet = get_object_or_404(
        Pet.objects.for_club(request.club).filter(status=Pet.Status.OWNED), pk=pet_id
    )
    if owner_can_act(request.user, pet):
        return pet
    char = pet.character
    if char.is_dead:
        reason = f"{char.name} has died, so their pets cannot be changed."
    elif char.is_archived:
        reason = f"{char.name} is archived, so their pets cannot be changed."
    else:
        reason = "That pet is not yours to change."
    return HttpResponseForbidden(reason, content_type="text/plain; charset=utf-8")


def _corral_redirect(request, club_slug):
    url = reverse("pets:corral", args=[club_slug])
    page = request.GET.get("page")
    if page:
        url = f"{url}?page={page}"
    return redirect(url)


def _toast(message, type="success"):
    return {"toast": {"message": message, "type": type}}


def _refused(request, reason):
    """Return a 403: a toast for HTMX, a plain forbidden page otherwise."""
    if is_htmx(request):
        return hx_response(status=403, trigger={"toast": {"message": reason, "type": "error"}})
    return HttpResponseForbidden(reason, content_type="text/plain; charset=utf-8")


def _reject(request, club_slug, message, status=400):
    """Return a client error: a toast for HTMX, a redirect with an error message otherwise."""
    if is_htmx(request):
        return hx_response(status=status, trigger={"toast": {"message": message, "type": "error"}})
    messages.error(request, message)
    return _corral_redirect(request, club_slug)


@club_member_required
@require_POST
def activate(request, club_slug, pet_id):
    """Set or clear the active pet. ``active=0`` clears, otherwise activates."""
    result = _owner_pet_or_error(request, pet_id)
    if isinstance(result, HttpResponseForbidden):
        return _refused(request, result.content.decode())
    pet = result

    if request.POST.get("active") == "0":
        clear_active(pet.character, request.user)
        message = f"{pet.name} is no longer active."
    else:
        set_active(pet, request.user)
        message = f"{pet.name} is now your active pet."

    if is_htmx(request):
        return hx_response(refresh=True, trigger=_toast(message))
    messages.success(request, message)
    return _corral_redirect(request, club_slug)


@club_member_required
@require_POST
def rename(request, club_slug, pet_id):
    """Rename a pet (name only, max 80). Any other POST key is ignored."""
    result = _owner_pet_or_error(request, pet_id)
    if isinstance(result, HttpResponseForbidden):
        return _refused(request, result.content.decode())
    pet = result

    name = (request.POST.get("name") or "").strip()
    if not name:
        return _reject(request, club_slug, "A pet's name cannot be blank.")
    if len(name) > 80:
        return _reject(request, club_slug, "A pet's name cannot be longer than 80 characters.")
    if name == pet.name:
        if is_htmx(request):
            return hx_response()
        return _corral_redirect(request, club_slug)

    old_name = pet.name
    pet.name = name
    pet.save(update_fields=["name"])
    record_history(pet, "renamed", request.user, old={"name": old_name}, new={"name": name})

    message = f"Renamed {old_name} to {name}."
    if is_htmx(request):
        return hx_response(trigger=_toast(message))
    messages.success(request, message)
    return _corral_redirect(request, club_slug)


@club_member_required
@require_POST
def show(request, club_slug, pet_id):
    """Show or hide a pet to others. ``shown`` is ``1`` or ``0`` explicitly."""
    result = _owner_pet_or_error(request, pet_id)
    if isinstance(result, HttpResponseForbidden):
        return _refused(request, result.content.decode())
    pet = result

    wanted = "1" in request.POST.getlist("shown")
    message = None
    if pet.shown_to_others != wanted:
        pet.shown_to_others = wanted
        pet.save(update_fields=["shown_to_others"])
        kind = "shown" if wanted else "hidden"
        record_history(pet, kind, request.user)
        message = f"{pet.name} is now {'shown to others' if wanted else 'hidden'}."

    if is_htmx(request):
        pet.quote = sale_quote(pet, request.club)
        response = render(
            request,
            "pets/corral_card.html",
            {
                "pet": pet,
                "club_slug": club_slug,
                "can_act": True,
                "can_manage": can_manage_pets(request.user, request.club),
            },
        )
        return set_hx_headers(response, trigger=_toast(message) if message else None)

    if message:
        messages.success(request, message)
    return _corral_redirect(request, club_slug)
