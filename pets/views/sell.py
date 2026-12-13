"""View for selling a pet (P5: sell)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse

from accounts.htmx import htmx_or_redirect, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from pets.models import Pet
from pets.permissions import _owning_membership
from pets.pricing import sale_quote
from pets.services.sell import SaleRefused, sell_pet


def _get_refusal_reason(pet, quote):
    """Return a user-facing refusal reason for the given pet and quote."""
    if pet.character.is_dead:
        return "Dead characters cannot sell pets."
    if pet.character.is_archived:
        return "Archived characters cannot sell pets."
    if pet.status != Pet.Status.OWNED:
        return "This pet has already been sold or removed."
    if not quote.can_sell:
        return quote.reason
    return None


@club_member_required
def sell(request, club_slug, pet_id):
    """GET shows the sell confirmation. POST sells the pet."""
    pet = club_get_object_or_404(request, Pet, pk=pet_id)

    # Only the owner can sell; GMs and others get 403
    if _owning_membership(request.user, pet) is None:
        raise PermissionDenied

    # Get quote (reads current club pet_sale_percent)
    quote = sale_quote(pet, pet.character.club)

    # Check for refusal reasons (consistent for GET and POST)
    refusal_reason = _get_refusal_reason(pet, quote)

    if request.method == "POST":
        if refusal_reason:
            # Refusal: re-render with error, appropriate status code
            # Determine status code based on refusal type
            if pet.character.is_dead or pet.character.is_archived:
                status_code = 403
            elif pet.status != Pet.Status.OWNED:
                status_code = 409
            else:
                status_code = 400
            context = {
                "pet": pet,
                "quote": quote,
                "error": refusal_reason,
                "character": pet.character,
            }
            if is_htmx(request):
                return render(
                    request,
                    "pets/_sell_confirm.html",
                    context,
                    status=status_code,
                )
            # Non-HTMX: render full page with error
            return render(
                request,
                "pets/sell.html",
                context,
                status=status_code,
            )

        # No refusal: attempt the sale
        try:
            entry = sell_pet(pet, request.user)
            messages.success(request, entry.note)
            return htmx_or_redirect(request, reverse("pets:corral", args=[club_slug]))
        except SaleRefused as e:
            # Service-level refusal (e.g., concurrent sale)
            quote = sale_quote(pet, pet.character.club)  # Re-read after failed attempt
            context = {
                "pet": pet,
                "quote": quote,
                "error": str(e),
                "character": pet.character,
            }
            if is_htmx(request):
                return render(
                    request,
                    "pets/_sell_confirm.html",
                    context,
                    status=e.status_code,
                )
            # Non-HTMX: render full page with error
            return render(
                request,
                "pets/sell.html",
                context,
                status=e.status_code,
            )

    # GET: show confirm modal or page (with refusal reason if any)
    context = {
        "pet": pet,
        "quote": quote,
        "character": pet.character,
    }
    if refusal_reason:
        context["error"] = refusal_reason
    return render_modal_or_page(
        request,
        "pets/_sell_confirm.html",
        "pets/sell.html",
        context,
    )
