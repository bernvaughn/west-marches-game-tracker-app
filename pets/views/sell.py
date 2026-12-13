"""View for selling a pet (P5: sell)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from pets.models import Pet
from pets.permissions import _owning_membership
from pets.pricing import sale_quote
from pets.services.sell import SaleRefused, sell_pet


@club_member_required
def sell(request, club_slug, pet_id):
    """GET shows the sell confirmation. POST sells the pet."""
    pet = club_get_object_or_404(request, Pet, pk=pet_id)

    # Only the owner can sell; GMs and others get 403
    if _owning_membership(request.user, pet) is None:
        raise PermissionDenied

    # Get quote (reads current club pet_sale_percent)
    quote = sale_quote(pet, pet.character.club)

    if request.method == "POST":
        try:
            entry = sell_pet(pet, request.user)
            messages.success(request, entry.note)
            return htmx_or_redirect(request, reverse("pets:corral", args=[club_slug]))
        except SaleRefused as e:
            # Re-render with error, appropriate status code
            quote = sale_quote(pet, pet.character.club)  # Re-read after failed attempt
            return render(
                request,
                "pets/_sell_confirm.html",
                {
                    "pet": pet,
                    "quote": quote,
                    "error": str(e),
                    "character": pet.character,
                },
                status=e.status_code,
            )

    # GET: show confirm modal or page
    return render_modal_or_page(
        request,
        "pets/_sell_confirm.html",
        "pets/sell.html",
        {
            "pet": pet,
            "quote": quote,
            "character": pet.character,
        },
    )
